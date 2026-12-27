"""Static frontend contract checks; does not simulate real browser interaction."""
from html.parser import HTMLParser
from pathlib import Path
import re,sys
from collections import Counter
root=Path(sys.argv[1])
class UI(HTMLParser):
    def __init__(self):super().__init__();self.ids=[];self.actions=[];self.panels=[];self.assets=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if "id" in a:self.ids.append(a["id"])
        if "data-action" in a:self.actions.append(a["data-action"])
        if "data-panel" in a:self.panels.append(a["data-panel"])
        if tag in ("script","link") and (url:=a.get("src",a.get("href"))):self.assets.append(url)
u=UI();u.feed((root/"index.html").read_text())
js=(root/"app.js").read_text()
duplicates=[k for k,v in Counter(u.ids).items() if v>1]
assert not duplicates,duplicates
refs=set(re.findall(r'\$\(\s*"([A-Za-z0-9_-]+)"\s*\)',js))
assert not refs-set(u.ids),sorted(refs-set(u.ids))
assert set(u.panels)<set(u.ids),u.panels
for url in u.assets:
    assert url.startswith("/") and (root/url.lstrip("/")).is_file(),url
expected={"new","open","save","run","check","stop","doctor","tokens","problem-message","apply-fix","ai","send-ai","chatgpt-connect","chatgpt-send","chatgpt-disconnect","chatgpt-model","chatgpt-refresh","chatgpt-answer","code","filename","lang","file-list","tabs","clear","stdin","output"}
assert expected<=set(u.ids),sorted(expected-set(u.ids))
print(f"PASS: {len(u.ids)} unique HTML IDs, {len(refs)} literal JavaScript IDs, {len(u.actions)} menu actions, {len(u.panels)} panel targets; all script/style/icon assets local.")
