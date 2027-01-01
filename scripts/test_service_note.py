"""Encoded service recipes round-trip to the same generated worker dependencies."""
import unittest

from guest_service import reduction, worker
from service_note import decode, encode, FILTER, HEADER, MAGIC, MAX_SIZE
from vesh_build import predicates


def snapshot(pipe):
    with worker(pipe) as path:
        return {p.relative_to(path.parent): p.read_bytes()
                for p in path.parent.rglob("*") if p.is_file()}


class ServiceNote(unittest.TestCase):
    def test_round_trip(self):
        for source in ('vscan |>> vrel --sum=length',
                       'vscan "a\\nβ" |> vrel --field=@offset --ge=0 --count',
                       'vscan "a" |> vrel --field=@line --eq=42 --count --sum=offset',
                       'vscan --metrics |>> vrel --field=@latency_us --gt=10 --project="service_id,latency_us"'
                       ' |> vrel --field=@service_id --lt=18446744073709551615 --sum=latency_us --count'):
            with self.subTest(source=source):
                direct = reduction(source)
                note = encode(direct)
                restored = decode(note)
                self.assertEqual(encode(restored), note)
                self.assertEqual(list(predicates(direct)), list(predicates(restored)))
                self.assertEqual(snapshot(direct), snapshot(restored))

    def test_bad_header(self):
        note = encode(reduction('vscan ab |>> vrel --field=@length --gt=3 --sum=offset'))
        for at, value in ((0, 0), (8, 0), (8, 3), (9, 0), (9, 4), (9, 1), (10, 6),
                          (11, 3), (12, 1), (13, 128), (14, 0), (15, 99),
                          (16, 255), (16, 0), (17, 127), (18, 3), (19, 0), (19, 5)):
            with self.subTest(at=at, value=value), self.assertRaises(ValueError):
                decode(note[:at]+bytes([value])+note[at+1:])
        for malformed in [note[:i] for i in range(len(note))]+[note+b"\0",bytes(MAX_SIZE+1)]:
            self.assertRaises(ValueError, decode, malformed)
        self.assertRaises(ValueError, decode, HEADER.pack(MAGIC,1,1,3,255,0,0))
        self.assertRaises(ValueError, decode, HEADER.pack(MAGIC,0,1,3,0,0,0))
        self.assertRaises(ValueError, decode, HEADER.pack(MAGIC,2,3,6,6,0,0))
        self.assertRaises(ValueError, decode, HEADER.pack(MAGIC,1,1,3,255,4097,0)+bytes(4097))
        self.assertRaises(ValueError, decode, HEADER.pack(MAGIC,0,1,3,255,0,2049)
                          + FILTER.pack(0,2,42)*2049)

    def test_maximum(self):
        descriptor = HEADER.pack(MAGIC,1,3,3,1,4096,2048)+b"p"*4096+FILTER.pack(2,3,0)*2048
        self.assertEqual(len(descriptor), MAX_SIZE)
        self.assertEqual(encode(decode(descriptor)), descriptor)


if __name__ == "__main__":
    unittest.main(verbosity=2)
