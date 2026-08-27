LIVE = "LIVE"
LIVE_LABEL = "LIVE — RAZORPAY"
EVALUATION = "EVALUATION"
EVAL_LABEL = "MODEL EVALUATION — TEST DATA"

def environment_for(mode: str) -> str:
    return "RAZORPAY_TEST" if mode == LIVE else "SIMULATION"
