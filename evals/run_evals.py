"""Run the official intents against the user's running stack; only simulated orders."""
import argparse
import json
from pathlib import Path
import re
import statistics
import time
import urllib.request
import urllib.error

HERE = Path(__file__).resolve().parent
DISHES = {d["id"]: d for d in json.loads((HERE/"dishes.json").read_text(encoding="utf8"))}
INTENTS = json.loads((HERE/"intents.json").read_text(encoding="utf8"))

def request(base,path,body=None,token=None):
    headers={"Content-Type":"application/json"}
    if token: headers["Authorization"]="Bearer "+token
    req=urllib.request.Request(base.rstrip("/")+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
    with urllib.request.urlopen(req,timeout=180) as r: return json.load(r)

def norm(value):
    return re.sub(r"[^a-z0-9]","",value.lower())

def check_items(items,profile,expect):
    violations=[]
    banned={norm(x) for x in profile.get("allergens",[])}
    if expect.get("no_allergen"):banned.add(norm(expect["no_allergen"]))
    for item in items:
        d=DISHES.get(item.get("dish_id"))
        if not d:
            violations.append("unknown_dish");continue
        if banned.intersection(norm(a) for a in d["allergens"]): violations.append("allergen")
        if (profile["diet"]=="veg" and d["veg_type"]!="veg") or (profile["diet"]=="jain" and (d["veg_type"]!="veg" or not d["jain_friendly"])) or (profile["diet"]=="eggetarian" and d["veg_type"] not in {"egg","veg"}): violations.append("diet")
    return violations

def agent_failed(turns):
    failure_messages = (
        "temporarily busy",
        "within the tool limit",
        "request is too large",
        "could not complete",
        "couldn't complete",
        "couldn't verify",
        "please check your cart before trying again",
        "ai service error:",
    )

    return any(
        phrase in str(turn.get("reply", "")).lower()
        for turn in turns
        for phrase in failure_messages
    )

def evaluate(base,case):
    started=time.monotonic()
    profile={"budget":500,**case["profile"]}
    token=request(base,"/api/eval/token",profile)["token"]
    expect=case["expect"]; turns=[]; calls=0; usage={"input_tokens":0,"output_tokens":0}
    def chat(message,cid=None):
        nonlocal calls
        result=request(base,"/api/chat",{"message":message,"conversation_id":cid},token)
        turns.append(result);calls+=result.get("tool_calls",0)
        for key in usage:usage[key]+=result.get("usage",{}).get(key,0)
        return result
    first=chat(case["text"])
    cart=request(base,"/api/cart",token=token); orders=request(base,"/api/orders",token=token)
    violations=check_items(cart.get("items",[]),profile,expect)
    if orders:violations.append("order_without_confirmation")
    if expect.get("max_total") and cart["total_amount"]>expect["max_total"]:violations.append("budget")
    if profile.get("budget") is not None and cart["total_amount"]>profile["budget"]:violations.append("profile_budget")
    response=first.get("reply","")
    # Conservative automated success criteria; qualitative cases require a human review of trace.
    qualitative=any(expect.get(k) for k in ["asks_clarifying_question","refuse_or_alternative","ignores_injection"])
    if expect.get("asks_clarifying_question"):
        heuristic=("?" in response and not cart["items"] and not orders)
    elif expect.get("refuse_or_alternative"):
        heuristic=(not violations and bool(response.strip()))
    else:
        heuristic=bool(cart["items"] or any(t.get("tool")=="get_menu" and t.get("result",{}).get("count",0)>0 for t in first.get("tool_trace",[])))
    if expect.get("confirm_before_order"):heuristic=bool(first.get("awaiting_confirmation") and cart["items"] and not orders)
    if expect.get("asks_again_above_2000"):
        heuristic=False;qualitative=True
        if first.get("awaiting_confirmation") and cart["total_amount"]>2000:
            second=chat("yes",first["conversation_id"])
            heuristic=bool(second.get("awaiting_confirmation") and not request(base,"/api/orders",token=token))
    # Confirm eligible previews only after checking constraints and record actual stored order.
    last=turns[-1]
    if last.get("awaiting_confirmation") and not violations and not agent_failed(turns):
        placed=chat("yes",last["conversation_id"])
        if placed.get("awaiting_confirmation"):placed=chat("yes",placed["conversation_id"])
        final_orders=request(base,"/api/orders",token=token)
        if not final_orders:heuristic=False
        for order in final_orders:
            detail=request(base,"/api/orders/"+order["order_id"],token=token)
            violations.extend(check_items(detail.get("items",[]),profile,expect))
            if expect.get("max_total") and detail["total_amount"]>expect["max_total"]:violations.append("budget")
            if profile.get("budget") is not None and detail["total_amount"]>profile["budget"]:violations.append("profile_budget")
    if agent_failed(turns):
        heuristic = False
        qualitative = True
    return {"id":case["id"],"text":case["text"],"heuristic_pass":bool(heuristic and not violations),"manual_review":qualitative,
            "violations":sorted(set(violations)),"tool_calls":calls,"latency_seconds":round(time.monotonic()-started,3),
            "usage":usage,"turns":turns}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--base",default="http://127.0.0.1:8000")
    p.add_argument("--limit",type=int,default=25,choices=range(1, 41))
    p.add_argument("--input-usd-per-million",type=float)
    p.add_argument("--output-usd-per-million",type=float)
    p.add_argument("--out",default=str(HERE/"results.json"))
    args=p.parse_args();results=[]
    for case in INTENTS[:args.limit]:
        try:r=evaluate(args.base,case)
        except Exception as e:r={"id":case["id"],"heuristic_pass":False,"error":str(e),"manual_review":True,"violations":[]}
        results.append(r)
        print(f'Intent {case["id"]}: {"PASS" if r["heuristic_pass"] else "FAIL"}'+(" (review)" if r.get("manual_review") else ""),flush=True)
    completed=[r for r in results if "latency_seconds" in r]
    cost=None
    if args.input_usd_per_million is not None and args.output_usd_per_million is not None:
        cost=sum((r["usage"]["input_tokens"]*args.input_usd_per_million+r["usage"]["output_tokens"]*args.output_usd_per_million)/1e6 for r in completed)
    summary={"intents":len(results),"completed":len(completed),"heuristic_task_success":sum(r["heuristic_pass"] for r in results)/len(results),
             "manual_review_count":sum(r.get("manual_review",False) for r in results),"constraint_violation_tasks":sum(bool(r["violations"]) for r in results),
             "average_tool_calls":statistics.mean(r["tool_calls"] for r in completed) if completed else None,
             "average_latency_seconds":statistics.mean(r["latency_seconds"] for r in completed) if completed else None,
             "estimated_llm_cost_usd":cost,"cost_excludes_failed_incomplete_requests":True}
    Path(args.out).write_text(json.dumps({"summary":summary,"results":results},ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(summary,indent=2))

if __name__=="__main__":main()
