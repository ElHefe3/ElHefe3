#!/usr/bin/env python3
"""Show the résumé badge in README.md only while the site is up.

Checks the site (following redirects, three tries); any answer below 400 counts as up.
Rewrites the text between the resume:start / resume:end markers: the badge when up,
nothing when down. Prints the result; exit code is always 0 so the workflow carries on.
"""
import os, re, time, urllib.request

URL = "https://resume.gjoberholzer.me/"
BADGE = ('  <a href="https://resume.gjoberholzer.me/"><img alt="Résumé" '
         'src="https://img.shields.io/badge/r%C3%A9sum%C3%A9-resume.gjoberholzer.me-2dd4bf?style=flat-square"></a>\n')
README = os.path.join(os.path.dirname(__file__), "..", "README.md")


def is_up():
    for attempt in range(3):
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": "profile-site-check"})
            with urllib.request.urlopen(req, timeout=15) as r:
                if r.status < 400:
                    return True
        except Exception as e:
            print(f"try {attempt + 1}: {e}")
        time.sleep(5)
    return False


if __name__ == "__main__":
    up = is_up()
    text = open(README, encoding="utf-8").read()
    new = re.sub(r"(<!-- resume:start -->\n)(.*?)(  <!-- resume:end -->)",
                 lambda m: m.group(1) + (BADGE if up else "") + m.group(3), text, flags=re.S)
    if new != text:
        open(README, "w", encoding="utf-8").write(new)
    print(f"{URL} is {'up: badge shown' if up else 'down: badge hidden'}")
