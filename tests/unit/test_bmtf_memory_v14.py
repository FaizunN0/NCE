from __future__ import annotations
import random
import unittest
from nce.native.bmtf_native_v13 import NativeBMTFV13
from nce.native.bmtf_memory_v14 import NativeBMTFMemoryV14,build_native_bmtf_memory_v14

class NativeBMTFMemoryV14Tests(unittest.TestCase):
    def test_exact_transform_output_matches_v13(self):
        baseline=NativeBMTFV13();candidate=NativeBMTFMemoryV14()
        rng=random.Random(0x4E4345)
        corpora=[
            b"A"*64,b"ABRACADABRA"*1024,
            b"the quick brown fox jumps over the lazy dog\n"*512,
            bytes(rng.randrange(256) for _ in range(8192)),
            bytes((i*17+i//13)&0xFF for i in range(65536)),
            "NCE menjaga teks: Pacitan — lossless 数据完全。\n".encode("utf-8")*600,
        ]
        for raw in corpora:
            with self.subTest(size=len(raw)):
                self.assertEqual(candidate.transform(raw),baseline.transform(raw))
    def test_v13_and_v14_inverse_cross_decode(self):
        baseline=NativeBMTFV13();candidate=NativeBMTFMemoryV14()
        raw=b"worker=4 event=complete bytes=262144 codec=NCB1\n"*3000
        old=baseline.transform(raw);new=candidate.transform(raw)
        self.assertEqual(new,old)
        prefix,transformed=old
        raw_size=int.from_bytes(prefix[4:8],"little");primary=int.from_bytes(prefix[8:12],"little")
        self.assertEqual(candidate.inverse(transformed,raw_size,primary),raw)
        self.assertEqual(baseline.inverse(new[1],raw_size,primary),raw)
    def test_not_applicable_boundaries_match_v13(self):
        baseline=NativeBMTFV13();candidate=NativeBMTFMemoryV14()
        for raw in (b"",b"A",b"B"*63,b"C"*(4*1024*1024+1)):
            with self.subTest(size=len(raw)):
                self.assertIsNone(baseline.transform(raw));self.assertIsNone(candidate.transform(raw))
    def test_uses_separate_build_artifact(self):
        path=build_native_bmtf_memory_v14()
        self.assertTrue(path.is_file());self.assertNotEqual(path.name,"libnce_bmtf_v13.so")

if __name__=="__main__":unittest.main()
