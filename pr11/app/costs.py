import os

def settings():
    inp=float(os.getenv("LLM_PRICE_INPUT_PER_1M","0.30"))
    return {"input_per_1m":inp,"output_per_1m":float(os.getenv("LLM_PRICE_OUTPUT_PER_1M","2.50")),
            "cached_input_per_1m":float(os.getenv("LLM_PRICE_CACHED_INPUT_PER_1M") or inp/4),
            "mock_billable":os.getenv("MOCK_BILLABLE","1")=="1"}

def estimate(usage,*,provider=None,model=None,text=None):
    cfg=settings()
    if provider=="template" or provider=="mock" and not cfg["mock_billable"]: return 0.0
    if not usage or not isinstance(usage.get("prompt_tokens"),int) or not isinstance(usage.get("completion_tokens"),int): return None
    paid=max(0,usage["prompt_tokens"])
    cached=max(0,min(paid,int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)))
    return ((paid-cached)*cfg["input_per_1m"]+cached*cfg["cached_input_per_1m"]+
            max(0,usage["completion_tokens"])*cfg["output_per_1m"])/1_000_000
