# -*- coding: utf-8 -*-
"""
Zenodo 多线程分块下载器(应对跨境限速 + 本地 DNS 污染)。

- 本网络 zenodo.org 被 ISP DNS 污染(解析为 0.0.0.0),故通过
  DoH(alidns/doh.pub)解析真实 IP,并在 socket 层劫持 getaddrinfo,
  保持 TLS 的 SNI/证书校验仍针对 zenodo.org。
- 每个文件按 16MB 分块,12 线程并行,分段状态持久化,支持断点续传。
"""
import json
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
STATE = ROOT / "data" / "raw" / ".download_state.json"
RECORD = "14212427"
FILES = ["wt2.zip", "wt.zip", "5x.zip", "gaa.zip"]
SEG = 16 * 1024 * 1024
WORKERS = 16

ZENODO_IPS = [
    "188.185.42.113", "137.138.121.78", "188.185.45.63",
    "188.185.51.60", "188.185.40.132", "188.185.47.192",
]


def resolve_ips():
    """DoH 解析, 追加新 IP 到候选列表。"""
    for doh in (
        "https://dns.alidns.com/resolve?name=zenodo.org&type=A",
        "https://doh.pub/dns-query?name=zenodo.org&type=A",
    ):
        try:
            r = requests.get(doh, headers={"accept": "application/dns-json"}, timeout=15)
            for a in r.json().get("Answer", []):
                if a.get("type") == 1 and a["data"] not in ZENODO_IPS:
                    ZENODO_IPS.append(a["data"])
        except Exception:
            pass
    return ZENODO_IPS


class IPPick:
    """维护当前可用 IP;socket 层劫持 DNS。"""

    def __init__(self):
        self.ips = resolve_ips()
        self.idx = 0
        self._patched = False

    def current(self):
        return self.ips[self.idx % len(self.ips)]

    def rotate(self):
        self.idx += 1
        self.patch()
        print(f"  [ippick] 切换到 {self.current()}", flush=True)

    def patch(self):
        ip = self.current()
        real_getaddrinfo = socket.getaddrinfo

        def fake(host, *a, **k):
            if host == "zenodo.org":
                return real_getaddrinfo(ip, *a, **k)
            return real_getaddrinfo(host, *a, **k)

        socket.getaddrinfo = fake
        self._patched = True


def fetch_range(sess, url, start, end, pick, tries=8):
    last = None
    for t in range(tries):
        try:
            r = sess.get(url, headers={"Range": f"bytes={start}-{end}"},
                         timeout=(30, 240))
            if r.status_code in (200, 206) and len(r.content) == end - start + 1:
                return r.content
            last = f"status={r.status_code} len={len(r.content)}"
        except Exception as e:  # noqa: BLE001
            last = repr(e)[:120]
        pick.rotate()
        time.sleep(2 + t)
    raise RuntimeError(f"段 {start}-{end} 失败: {last}")


def file_size(sess, url):
    r = sess.get(url, headers={"Range": "bytes=0-0"}, timeout=60)
    cr = r.headers.get("Content-Range", "")
    if "/" in cr:
        return int(cr.split("/")[-1])
    raise RuntimeError(f"无法获取大小: {r.status_code} {cr}")


def download_file(name, pick, state):
    url = f"https://zenodo.org/api/records/{RECORD}/files/{name}/content"
    dest = RAW / name
    st = state.setdefault(name, {"size": 0, "seg": SEG, "done": []})
    sess = requests.Session()

    size = file_size(sess, url)
    if st["size"] != size or not dest.exists() or dest.stat().st_size != size:
        st.update(size=size, seg=SEG, done=[False] * ((size + SEG - 1) // SEG))
        with open(dest, "wb") as f:
            f.truncate(size)
        print(f"{name}: 总大小 {size/1e6:.1f}MB, {len(st['done'])} 段", flush=True)
    else:
        print(f"{name}: 续传, 已完成 {sum(st['done'])}/{len(st['done'])} 段", flush=True)

    todo = [i for i, d in enumerate(st["done"]) if not d]
    t0 = time.time()
    done_bytes = 0
    for pass_no in range(6):  # 整文件最多 6 轮,失败的段进入下一轮
        if not todo:
            break
        with ThreadPoolExecutor(WORKERS) as ex:
            futs = {}
            for i in todo:
                start = i * SEG
                end = min(size, start + SEG) - 1
                futs[ex.submit(fetch_range, sess, url, start, end, pick)] = i
            failed = []
            for fut in as_completed(futs):
                i = futs[fut]
                try:
                    data = fut.result()
                except Exception as e:  # noqa: BLE001
                    print(f"  {name} 段 {i+1} 本轮失败: {str(e)[:80]}", flush=True)
                    failed.append(i)
                    continue
                with open(dest, "r+b") as f:
                    f.seek(i * SEG)
                    f.write(data)
                st["done"][i] = True
                done_bytes += len(data)
                el = time.time() - t0
                print(
                    f"  {name} 段 {i+1}/{len(st['done'])} 完成 "
                    f"({sum(st['done'])/len(st['done'])*100:.0f}%, "
                    f"{done_bytes/1e6/el*8/1000:.2f} Mbit/s)",
                    flush=True,
                )
                STATE.write_text(json.dumps(state), encoding="utf-8")
        todo = failed
        if todo:
            print(f"  {name} 第 {pass_no+1} 轮结束, {len(todo)} 段待重试", flush=True)
            time.sleep(30)
    if all(st["done"]):
        print(f"{name}: 完成 ({size/1e6:.1f}MB, 用时 {(time.time()-t0)/60:.1f} 分钟)",
              flush=True)
    else:
        print(f"{name}: 仍有 {sum(1 for d in st['done'] if not d)} 段未完成, "
              f"下次运行将继续", flush=True)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    pick = IPPick()
    pick.patch()
    only = sys.argv[1:] or FILES
    for name in only:
        download_file(name, pick, state)
        STATE.write_text(json.dumps(state), encoding="utf-8")
    print("全部完成", flush=True)


if __name__ == "__main__":
    main()
