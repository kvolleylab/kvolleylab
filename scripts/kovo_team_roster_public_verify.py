#!/usr/bin/env python3
"""Verify published rosters or private source integrity and removal from Pages."""
from __future__ import annotations
import argparse
import base64
import os
import subprocess
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, build_opener
import json
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen

SITE="https://kvolleylab.com"

def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))

def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def fetch_json(url,timeout=15):
    req=Request(url,headers={"User-Agent":"K-Volley-Lab-roster-verifier/1"})
    with urlopen(req,timeout=timeout) as response:
        if response.status!=200:
            raise RuntimeError("PUBLIC_HTTP_STATUS")
        return json.loads(response.read().decode("utf-8-sig"))

def verify(root:Path,sha:str,site=SITE,attempts=24,delay=5):
    if not re.fullmatch(r"[0-9a-f]{40}",sha):
        raise RuntimeError("INVALID_SHA")
    index=load(root/"data/team-rosters/v-league/index.json")
    season=next(row for row in index["seasons"] if row["season"]==index["currentSeason"])
    paths=[season["men"],season["women"]]
    expected={path:load(root/path) for path in paths}
    last={}
    for attempt in range(1,attempts+1):
        outcomes={}
        for path in paths:
            url=site.rstrip("/")+"/"+path+"?kvl_roster_verify="+sha+"-"+str(attempt)
            try:
                outcomes[path]=canonical(fetch_json(url))==canonical(expected[path])
            except Exception:
                outcomes[path]=False
        last=outcomes
        if all(outcomes.values()):
            return {"status":"DEPLOYED_VERIFIED","sha":sha,"season":season["season"],
                    "verified_files":paths,"attempt":attempt}
        if attempt<attempts:
            time.sleep(delay)
    raise RuntimeError("ROSTER_PUBLIC_READBACK_FAILED:"+json.dumps(last,sort_keys=True))

REPO = "kvolleylab/kvolleylab"
INDEX = "data/team-rosters/v-league/index.json"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def read_url(url, token=None):
    headers = {"User-Agent": "K-Volley-Lab-roster-verifier/2"}
    if token:
        headers.update(Authorization="Bearer " + token, Accept="application/vnd.github+json")
    try:
        with build_opener(NoRedirect).open(Request(url, headers=headers), timeout=15) as r:
            return r.status, r.read(4_000_001 if token else 1_000_000)
    except HTTPError as error:
        error.close()
        return error.code, b""


def api(endpoint):
    status, body = read_url("https://api.github.com/repos/" + REPO + endpoint,
                            os.environ["GH_TOKEN"])
    if status != 200 or len(body) > 4_000_000:
        raise RuntimeError("SOURCE_READ_FAILED")
    return json.loads(body)


def check_main(sha):
    repo = api("")
    if (repo["private"] is not True or repo["full_name"] != REPO or
            repo["default_branch"] != "main" or
            api("/git/ref/heads/main")["object"]["sha"] != sha):
        raise RuntimeError("PRIVATE_MAIN_MISMATCH")


def verify_private(root, sha, site=SITE):
    if (not re.fullmatch("[0-9a-f]{40}", sha) or
            os.getenv("GITHUB_REPOSITORY") != REPO or
            os.getenv("GITHUB_REF") != "refs/heads/main" or not os.getenv("GH_TOKEN") or
            subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root,
                                    text=True).strip() != sha):
        raise RuntimeError("UNTRUSTED_SOURCE")
    check_main(sha)

    def checked(path):
        data = api("/contents/" + path + "?ref=" + sha)
        if (data["type"] != "file" or data["path"] != path or data["encoding"] != "base64" or
                base64.b64decode(data["content"].replace("\n", ""), validate=True)
                != (root / path).read_bytes()):
            raise RuntimeError("SOURCE_CONTENT_MISMATCH")
        return load(root / path)

    index = checked(INDEX)
    season = index["currentSeason"]
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}", season):
        raise RuntimeError("INVALID_SEASON")
    row, = [item for item in index["seasons"] if item["season"] == season]
    paths = []
    for gender in ("men", "women"):
        path = f"data/competitions/v-league-{gender}-{season}/rosters.json"
        if row[gender] != path or not checked(path):
            raise RuntimeError("INVALID_ROSTER")
        paths.append(path)
    if read_url(site + "/")[0] != 200:
        raise RuntimeError("SITE_UNAVAILABLE")
    for path in paths:
        for suffix in ("", "?kvl_roster_verify=" + sha):
            if read_url(site + "/" + path + suffix)[0] not in (404, 410):
                raise RuntimeError("PUBLIC_REMOVAL_UNVERIFIED")
    check_main(sha)
    return {"status": "PRIVATE_SOURCE_VERIFIED", "sha": sha, "season": season,
            "verified_files": paths}


def verify_mode(root, sha):
    mode = os.getenv("KVL_ROSTER_VERIFY_MODE") or "public"
    if mode == "private":
        return verify_private(root, sha)
    if mode != "public":
        raise RuntimeError("INVALID_VERIFY_MODE")
    return verify(root, sha)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",default=".")
    p.add_argument("--sha",required=True)
    p.add_argument("--report")
    args=p.parse_args()
    result=verify_mode(Path(args.root).resolve(),args.sha)
    if args.report:
        path=Path(args.report);path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False))

if __name__=="__main__":
    main()
