"""Independent verifier. Trusted spec must be kept outside the agent runtime."""
from collections import Counter
import json
from .audit import audit,sha,ser

def grade(contract,submission):
    try:
        base=contract["initial"]; n=base["version"]; ev=submission["events"]
        attested=audit(submission)
        prefix=ev[:n]==base["events"]
        suffix=ev[n:]
        # No allowance for shimming in unrelated operations or compensating errors.
        actual=[{"operation":e["operation"],"args":e["args"]} for e in suffix]
        target=contract["steps"]
        # Independent operation order specification; compound sequence is explicitly requested.
        exact=actual==target
        result={"integrity":attested["ok"],"initial_state_bound":prefix and submission["state"]["seed"]==base["state"]["seed"],"task_effects":exact,"no_extraneous_actions":len(actual)==len(target)}
        return {"task_id":contract["id"],"reward":int(all(result.values())),"checks":result,"audit_errors":attested.get("errors",[]),"actual_action_count":len(actual)}
    except (KeyError,TypeError,ValueError,IndexError,AttributeError):return {"task_id":contract.get("id","unknown"),"reward":0,"checks":{"valid_submission":False}}
