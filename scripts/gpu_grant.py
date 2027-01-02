"""Apply the native Aegis GPU channel policy to one signed guest."""
from functools import lru_cache
from struct import pack

from astral_manifest import check
import local_library

AD102, AGX = 1, 2
DEVICES = {"ad102": AD102, "agx": AGX}


@lru_cache(maxsize=1)
def engine():
    return local_library.load("aegis/gpu", "gpu_grant", {
        "bind": ("word_buffer", "words", "bytes", "bytes", "bytes"),
        "lengths": ("words", "bytes"),
        "begin": ("word_buffer", "bytes"),
        "complete": ("word_buffer", "words", "bytes", "u64"),
        "retire": ("word_buffer", "words", "bytes"),
    }, ("aegis",))


class Grant:
    def __init__(self, image, group, domain, tag, epoch):
        self.driver = engine()
        self.state = bytearray(16*8)
        self.identity = image.pkg.manifest.root
        self.device = image.gpu
        self.key = pack("<6Q", self.device, group, 1, domain, tag, epoch)
        self.serial = self.stamp = 0
        check(self.driver.call("bind", self.state, self.key, image.cbom,
                               image.root, self.identity) == 1, "GPU attachment refused")

    def shape(self, header):
        lengths = self.driver.call("lengths", bytes(self.state), header)
        check(lengths, "GPU command outside grant")
        return lengths & 0xffffffff, lengths >> 32

    def begin(self, data):
        serial = self.driver.call("begin", self.state, data)
        check(serial, "invalid GPU command")
        self.serial = serial
        self.stamp = serial if self.device == AD102 else serial*256
        return serial

    def complete(self, stamp, size):
        receipt = self.key+pack("<QQ", self.serial, stamp)
        check(self.driver.call("complete", self.state, receipt, self.identity, size) == 1,
              "GPU completion did not match the loan")

    def retire(self):
        receipt = self.key+pack("<QQ", self.serial, self.stamp)
        check(self.driver.call("retire", self.state, receipt, self.identity) == 3,
              "failed to retire GPU channel")
