// Single-use wasm32 reactor. No imported functions. The caller owns no pointer
// in this address space and copies replies only after checking both extents.
#include <stdint.h>
#include <string.h>
#include <dav1d/dav1d.h>
#include <hb.h>
#include <hb-ot.h>
#include <ogg/ogg.h>
#include <src/webp/decode.h>

enum { pixels = 1 << 20, max_glyphs = 16384 };
static uint8_t input[4 << 20], reply[16 + pixels * 4];

__attribute__((export_name("address")))
uint32_t address(uint32_t lane) {
    return (uintptr_t)(lane ? reply : input);
}

static void word(size_t pos, uint32_t value) {
    memcpy(reply + 4 * pos, &value, 4); // wasm32 is little-endian
}

static int frame(int w, int h) {
    if (w <= 0 || h <= 0 || w > 2048 || h > 2048 || w * h > pixels) return 0;
    memcpy(reply, "NDF1", 4);
    word(1, w);
    word(2, h);
    word(3, 1);
    return 16 + w * h * 4;
}

static int webp(size_t size) {
    WebPBitstreamFeatures info = {0};
    if (WebPGetFeatures(input, size, &info) != VP8_STATUS_OK || info.has_animation)
        return 0;
    int length = frame(info.width, info.height);
    if (!length || !WebPDecodeRGBAInto(input, size, reply + 16, length - 16, 4 * info.width))
        return 0;
    return length;
}

static uint8_t channel(int n) {
    n = (n + 128) >> 8;
    return n < 0 ? 0 : n > 255 ? 255 : n;
}

static int av1(size_t size) {
    Dav1dSettings settings;
    dav1d_default_settings(&settings);
    settings.n_threads = 1;
    settings.max_frame_delay = 1;
    settings.frame_size_limit = pixels;
    settings.logger.callback = NULL;
    Dav1dContext *decoder = NULL;
    Dav1dData data = {0};
    Dav1dPicture pic = {0};
    if (dav1d_open(&decoder, &settings)) return 0;
    uint8_t *copy = dav1d_data_create(&data, size);
    if (!copy) return 0;
    memcpy(copy, input, size);
    if (dav1d_send_data(decoder, &data) || dav1d_get_picture(decoder, &pic))
        return 0;
    const int w = pic.p.w, h = pic.p.h;
    const int mono = pic.p.layout == DAV1D_PIXEL_LAYOUT_I400;
    if (pic.p.bpc != 8 || (!mono && pic.p.layout != DAV1D_PIXEL_LAYOUT_I420))
        return 0;
    const int length = frame(w, h);
    if (!length || !pic.seq_hdr) return 0;
    const int matrix = pic.seq_hdr->mtrx, full = pic.seq_hdr->color_range;
    const int hd = matrix == DAV1D_MC_BT709;
    if (!mono && !hd && matrix != DAV1D_MC_BT601 && matrix != DAV1D_MC_BT470BG
        && matrix != DAV1D_MC_UNKNOWN) return 0;
    // BT.601 or BT.709, nearest 4:2:0 chroma sample. Unknown defaults to 601.
    int rv = full ? (hd ? 403 : 359) : (hd ? 459 : 409);
    int gu = full ? (hd ? 48 : 88) : (hd ? 55 : 100);
    int gv = full ? (hd ? 120 : 183) : (hd ? 136 : 208);
    int bu = full ? (hd ? 475 : 454) : (hd ? 541 : 516);
    uint8_t *dst = reply + 16;
    for (int row = 0; row < h; ++row) {
        const uint8_t *line = (const uint8_t *)pic.data[0] + row * pic.stride[0];
        for (int col = 0; col < w; ++col) {
            int y = full ? line[col] * 256 : (line[col] - 16) * 298;
            int uv = (row / 2) * pic.stride[1] + col / 2;
            int u = mono ? 0 : ((const uint8_t *)pic.data[1])[uv] - 128;
            int v = mono ? 0 : ((const uint8_t *)pic.data[2])[uv] - 128;
            *dst++ = channel(y + rv * v);
            *dst++ = channel(y - gu * u - gv * v);
            *dst++ = channel(y + bu * u);
            *dst++ = 255;
        }
    }
    return length;
}

// One complete, CRC-checked beginning-of-stream page and its first packet.
static int ogg(size_t size) {
    ogg_sync_state sync;
    ogg_page page;
    ogg_stream_state stream;
    ogg_packet packet;
    if (ogg_sync_init(&sync)) return 0;
    char *buf = ogg_sync_buffer(&sync, size);
    if (!buf) return 0;
    memcpy(buf, input, size);
    if (ogg_sync_wrote(&sync, size) || ogg_sync_pageout(&sync, &page) != 1 ||
        page.header_len + page.body_len != size || ogg_page_continued(&page) ||
        !ogg_page_bos(&page) || ogg_page_pageno(&page) != 0 ||
        ogg_stream_init(&stream, ogg_page_serialno(&page)) ||
        ogg_stream_pagein(&stream, &page) || ogg_stream_packetout(&stream, &packet) != 1 ||
        !packet.b_o_s || packet.bytes <= 0 || packet.bytes > 65025)
        return 0;
    memcpy(reply, packet.packet, packet.bytes);
    return packet.bytes;
}

// Prefix is an OpenType face, suffix is one UTF-8 run. Units are 1/1024 em.
static int shape(size_t size, size_t prefix) {
    if (!prefix || prefix >= size || size - prefix > 65536) return 0;
    hb_blob_t *blob = hb_blob_create((const char *)input, prefix, HB_MEMORY_MODE_READONLY,
                                     NULL, NULL);
    hb_face_t *face = hb_face_create(blob, 0);
    if (!hb_face_get_glyph_count(face)) return 0;
    hb_font_t *font = hb_font_create(face);
    hb_ot_font_set_funcs(font);
    hb_font_set_scale(font, 1024, 1024);
    hb_buffer_t *run = hb_buffer_create();
    hb_buffer_set_language(run, hb_language_from_string("und", 3));
    hb_buffer_add_utf8(run, (const char *)input + prefix, size - prefix, 0, size - prefix);
    hb_buffer_guess_segment_properties(run);
    if (!hb_shape_full(font, run, NULL, 0, NULL) || !hb_buffer_allocation_successful(run))
        return 0;
    unsigned count = hb_buffer_get_length(run);
    if (!count || count > max_glyphs) return 0;
    hb_glyph_info_t *glyphs = hb_buffer_get_glyph_infos(run, NULL);
    hb_glyph_position_t *pos = hb_buffer_get_glyph_positions(run, NULL);
    if (!glyphs || !pos) return 0;
    for (unsigned i = 0; i < count; ++i) {
        word(6 * i, glyphs[i].codepoint);
        word(6 * i + 1, glyphs[i].cluster);
        word(6 * i + 2, pos[i].x_advance);
        word(6 * i + 3, pos[i].y_advance);
        word(6 * i + 4, pos[i].x_offset);
        word(6 * i + 5, pos[i].y_offset);
    }
    return 24 * count;
}

// Every dispatch owns a fresh Wasm instance. On every edge, including a
// trap or a fuel stop, the caller drops the whole allocation region.
__attribute__((export_name("decode")))
int decode(uint32_t kind, uint32_t size, uint32_t prefix) {
    if (!size || size > sizeof(input) || (kind != 4 && prefix)) return 0;
    switch (kind) {
    case 1: return webp(size);
    case 2: return av1(size);
    case 3: return ogg(size);
    case 4: return shape(size, prefix);
    default: return 0;
    }
}
