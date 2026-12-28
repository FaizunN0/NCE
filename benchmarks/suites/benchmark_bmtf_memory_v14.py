#!/usr/bin/env python3
"""Compare original and scratch-reuse BMTF in the full NCE hybrid worker."""
from __future__ import annotations
import argparse,hashlib,json,os,platform,resource,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
CORPORA=("repeated-text","structured-jsonl","csv","python-source","logs","multilingual","random")

def peak_rss_bytes():
    value=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value if sys.platform=="darwin" else value*1024)

def child(corpus,size,mode):
    from benchmarks.suites.benchmark_hybrid_codecs_v1 import _corpus
    from benchmarks.suites.benchmark_drawing_v1 import _decode_best
    import nce.core.engine_v13 as engine
    import nce.core.bmtf_v13 as bmtf_module
    import nce.core.combined_v13 as combined_module
    from nce.native.bmtf_native_v13 import NativeBMTFV13
    codec_class=NativeBMTFV13
    if mode=="candidate":
        from nce.native.bmtf_memory_v14 import NativeBMTFMemoryV14
        codec_class=NativeBMTFMemoryV14
    bmtf_module.NativeBMTFV13=codec_class
    combined_module.NativeBMTFV13=codec_class
    raw=_corpus(corpus,size);digest=hashlib.sha256(raw).hexdigest()
    started=time.perf_counter()
    payload,codec_id,raw_fallback=engine._compress_chunk_worker(raw,"native")
    encode_seconds=time.perf_counter()-started
    restored=_decode_best(payload,codec_id,len(raw))
    if restored!=raw or hashlib.sha256(restored).hexdigest()!=digest:
        raise SystemExit("hybrid BMTF memory profile failed exact round-trip")
    return {"corpus":corpus,"mode":mode,"raw_bytes":len(raw),"source_sha256":digest,
        "payload_bytes":len(payload),"codec_id":codec_id,"raw_fallback":bool(raw_fallback),
        "encode_seconds":round(encode_seconds,6),"roundtrip_exact":True,
        "peak_rss_bytes":peak_rss_bytes(),"python":sys.version.split()[0],
        "platform":platform.platform()}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size",type=int,default=1024*1024);parser.add_argument("--output",type=Path)
    parser.add_argument("--child-corpus",choices=CORPORA);parser.add_argument("--child-mode",choices=("baseline","candidate"))
    args=parser.parse_args()
    if not 4096<=args.size<=4*1024*1024:parser.error("--size must be between 4096 and 4194304 bytes")
    if args.child_corpus:
        if args.child_mode not in ("baseline","candidate"):parser.error("--child-mode is required")
        print(json.dumps(child(args.child_corpus,args.size,args.child_mode),sort_keys=True));return 0
    script=str(Path(__file__).resolve());results=[]
    for corpus in CORPORA:
        for mode in ("baseline","candidate"):
            proc=subprocess.run([sys.executable,"-B",script,"--child-corpus",corpus,"--child-mode",mode,"--size",str(args.size)],
                check=True,capture_output=True,text=True,env={**os.environ,"PYTHONHASHSEED":"0"})
            results.append(json.loads(proc.stdout.strip().splitlines()[-1]))
    pairs=[]
    for corpus in CORPORA:
        base=next(x for x in results if x["corpus"]==corpus and x["mode"]=="baseline")
        candidate=next(x for x in results if x["corpus"]==corpus and x["mode"]=="candidate")
        pairs.append({"corpus":corpus,"baseline_payload_bytes":base["payload_bytes"],
            "candidate_payload_bytes":candidate["payload_bytes"],
            "same_payload_bytes":base["payload_bytes"]==candidate["payload_bytes"],
            "same_codec_id":base["codec_id"]==candidate["codec_id"],
            "baseline_peak_rss_bytes":base["peak_rss_bytes"],"candidate_peak_rss_bytes":candidate["peak_rss_bytes"],
            "peak_rss_delta_bytes":base["peak_rss_bytes"]-candidate["peak_rss_bytes"],
            "baseline_encode_seconds":base["encode_seconds"],"candidate_encode_seconds":candidate["encode_seconds"],
            "candidate_roundtrip_exact":candidate["roundtrip_exact"]})
    report={"benchmark":"NCE BMTF v14 scratch-array reuse A/B","size_bytes":args.size,
        "corpora":list(CORPORA),"results":results,"comparison":pairs,
        "summary":{"cases":len(results),"pairs":len(pairs),
            "exact_roundtrip_cases":sum(x["roundtrip_exact"] for x in results),
            "payload_identical_pairs":sum(x["same_payload_bytes"] for x in pairs),
            "codec_identical_pairs":sum(x["same_codec_id"] for x in pairs),
            "rss_reduced_pairs":sum(x["peak_rss_delta_bytes"]>0 for x in pairs),
            "peak_rss_saved_total_bytes":sum(x["peak_rss_delta_bytes"] for x in pairs)},
        "interpretation":"BMTF v14 reuses the shifted-position scratch array as the next rank array after counting sort. Transform and archive payload should remain byte-identical. Process peak RSS is measured in isolated child processes and can vary with allocator/runtime noise."}
    rendered=json.dumps(report,ensure_ascii=False,indent=2);print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(rendered+"\n",encoding="utf-8")
    if len(results)!=len(CORPORA)*2 or any(not x["roundtrip_exact"] for x in results):
        raise SystemExit("BMTF memory A/B benchmark failed exactness or result count")
    if any(not x["same_payload_bytes"] or not x["same_codec_id"] for x in pairs):
        raise SystemExit("BMTF memory optimization changed hybrid codec output")
    return 0
if __name__=="__main__":raise SystemExit(main())
