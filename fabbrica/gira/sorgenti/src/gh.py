import json,sys,urllib.request,urllib.parse
def g(p):
    try: return json.load(urllib.request.urlopen("https://api.github.com"+p,timeout=40))
    except Exception as e: return {"err":str(e)}
m=sys.argv[1]
if m=="code":
  for q in sys.argv[2:]:
    r=g("/search/code?per_page=30&q="+urllib.parse.quote(q)); print("==",q,r.get("total_count"),r.get("err",""),r.get("message",""))
    for i in r.get("items",[]): print("  ",i["repository"]["full_name"],i["path"])
if m=="repo":
  for q in sys.argv[2:]:
    r=g("/search/repositories?per_page=12&q="+urllib.parse.quote(q)); print("==",q,r.get("total_count"),r.get("err",""))
    for i in r.get("items",[]): print("  ",i["full_name"],i["size"]//1024,"MB",(i["license"] or {}).get("spdx_id"),(i["description"] or "")[:80])
if m=="tree":
  repo,ref,pat=sys.argv[2:5]
  import re
  r=g(f"/repos/{repo}/git/trees/{ref}?recursive=1"); print(r.get("err",""),r.get("truncated"))
  for i in r.get("tree",[]):
    if i["type"]=="blob" and re.search(pat,i["path"],re.I): print(i.get("size",0)//1024,"KB",i["path"])
