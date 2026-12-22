# Design

## Context
The model can request tools out of order, even when instructed otherwise.

## Goals / Non-Goals
Ensure the final submitted roster drives conditional comparison before DD. Preserve DT-1 and historical audit records.

## Decisions
Defer conditional agent requests to the completion callback shared by both execution modes. Keep direct tools usable. Skip a screening worker only when every assigned item has eligible approved evidence. Re-evaluate eligibility at the gate. Ignore automatic unavailable attempts only for eligible reuse.

For a fresh list after expiry or a director change, use a prior identity only to corroborate the fresh officer ID and birth month. Preserve the full lookup date and the original check dates separately. If an analyst adopts an official candidate after a targeted refresh, bind the updated roster only when the original signature still matches. Other edits invalidate the decision.

## Verification
Replay the periodic review with the approved pack, seven submitted directors and automated unavailable attempts. On day seven expect zero registry calls. After expiry expect one full retrieval. A matching fresh response should yield seven resolved links. A changed officer ID or conflicting birth month must stay unresolved. Model calls for fully covered identity and sanctions workers should be zero. Required adverse media and CRA remain due. An open hit still blocks reuse and submission until human review.

Use `tests/test_registry_order.py` for the scripted worker regression, including an early request and a repeated request after two directors. `tests/test_dt1.py` verifies the seven checklist combinations, and `tests/test_registry_reuse.py` exercises the approval and validity boundaries.

## Risks / Trade-offs
Missing or stale evidence retains the fresh path. Deferral removes registry output from the extraction prompt, so persist the final decision and comparison in state and audit it.
