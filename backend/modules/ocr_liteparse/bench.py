"""Benchmark: seconds per page and peak process memory over a folder of sample files (PRD step 0).

    python -m modules.ocr_liteparse.bench <folder> [--lang gu]      # from backend/

Peak memory is the process peak resident set (Windows PeakWorkingSetSize, Linux ru_maxrss), which counts the native
PDFium/Tesseract allocations that tracemalloc cannot see. Prints file names and counts only, never document text.
"""
import argparse
import ctypes
import sys
import time
from pathlib import Path

from . import service


def peak_rss_mb() -> float:
    if sys.platform == "win32":
        class Counters(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
                (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                               "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                                               "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
        c = Counters(cb=ctypes.sizeof(Counters))
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.K32GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong]
        if not k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
            raise OSError("GetProcessMemoryInfo failed")
        return c.PeakWorkingSetSize / 2**20
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # KiB on Linux


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--lang", default=None, help="hint as in ?lang= (default: en+hi+gu)")
    args = ap.parse_args(argv)
    engine = service.LiteParseEngine()
    print(f"backend={engine.backend} dpi={service.OCRIA_DPI if engine.backend == 'ocria-nano' else service.TESSERACT_DPI} "
          f"workers={service.OCR_WORKERS} start_peak_rss={peak_rss_mb():.0f}MB")
    total_pages = total_s = 0
    for f in sorted(p for p in args.folder.iterdir() if p.is_file()):
        start = time.perf_counter()
        try:
            pages = service.extract(f.read_bytes(), args.lang, engine)["pages"]
        except service.ExtractError as e:
            print(f"{f.name}: {e.code}")
            continue
        s = time.perf_counter() - start
        blocks = sum(len(p["blocks"]) for p in pages)
        total_pages, total_s = total_pages + len(pages), total_s + s
        print(f"{f.name}: pages={len(pages)} blocks={blocks} s/page={s / len(pages):.2f} peak_rss={peak_rss_mb():.0f}MB")
    if total_pages:
        print(f"TOTAL pages={total_pages} seconds={total_s:.1f} s/page={total_s / total_pages:.2f} peak_rss={peak_rss_mb():.0f}MB")


if __name__ == "__main__":
    main()
