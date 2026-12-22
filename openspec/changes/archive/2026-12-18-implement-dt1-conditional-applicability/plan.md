# DT-1 implementation and verification
1. Validate proposal and capability deltas before editing the application. Keep existing data and unrelated changes intact.
2. Freeze submitted evidence and link outcome to pack. Derive source eligibility from approval, documented conditions and handoffs. Recheck at use.
3. Evaluate markers by party and activity. Route uncovered work to tools, register, evidence gaps and gate. Show reasons and original dates. Require owner confirmation against unchanged approved terms and fresh authorisation after changes.
4. Test with isolated stores and scripted providers. Demo days only: registry 90, KYC 365, AML 180, sanctions 30, IDV 365, media 30, CRA 180, financial 365, credit reference 90.
## Acceptance scenarios
01 New dealer - all required fresh
02 New franchise - eligible conditional results only
03 Increased borrowing - keep current financial, security and pricing requirements
04 Acquisition - required checks including affected parties
05 Disposal - conditional checks and fresh security
06 Director change - new person checked, security excluded, unchanged terms confirmed
07 Periodic review - fresh CRA/media and financial review
08 Approval lifecycle - reject premature, declined and outstanding conditions, accept evidenced approvals with handoffs including completion
09 Age - inclusive boundary, expired, future, missing, unconfigured
10 New, changed and ambiguous director identities - no unsafe reuse
11 No eligible history - collect fresh
12 Revalidate before submission - expiry, revoked source and changed terms
## Release
Exercise sample 01 plus 04 director, 05 periodic and 06 franchise. Check backend suite, distributed parity, frontend typecheck/build, strict specs and Docker health. Roll back by restoring prior application image and retaining immutable history.

## Decision rules and control points

| Decision | Trigger | Workflow and gate |
| --- | --- | --- |
| PERFORM | Required work or no trustworthy prior match | Obtain fresh evidence. A current-case result takes precedence. |
| REFRESH | Matched identity with missing, expired, undated or otherwise ineligible evidence | Request only the uncovered check. Show the reason in the register. |
| REUSE | Verified subject and current evidence from an eligible approval | Skip the duplicate check and credit its register line with the original date and reference. |
| PARTIAL_REFRESH | Some register lines are covered | Work only the remaining lines. |
| CONFIRM | Eligible approved terms with no proposed change on a review or director change | Obtain the named owner's reason. Recheck the approved version and exposure when the form is submitted. |
| CONFIRMED | Current owner confirmation matches the approved terms and case inputs | Satisfy both request and pricing. Withdraw on a new request. |
| NOT_APPLICABLE | DT-1 excludes the activity | Omit from the denominator and suppress the security tool and narrative when excluded. |

1. Keep the intake checklist unchanged. Combine types using R before C before N/A. Distinguish the director-only affected-person scope from a general requirement for fresh checks. A combined acquisition retains full coverage.
2. Select by verified company registration. Compare submitted version, hash, approval and downstream terms. Require active or completed handoffs, a dated human decision and evidence against every condition. Use the newest qualified approval and break ties by case sequence. Reject unprovable legacy links. Keep name-only related cases out of this decision.
3. Match unique officer IDs or company numbers. Recheck name, birth month for people, role, ownership and relevant details. Ambiguous records need fresh work. Never let reuse resolve an active hit. Do not substitute prior consent, privacy acknowledgement or human review.
4. Recompute the same decisions at screening, merge, case detail, human review and submission. Persist source identifiers with immutable pack evidence. Show individual item reasons in the workbench under DT-1 requirements. Route pending confirmations to Request. Retain independent pricing approval for every new proposal.
5. In production every missing validity setting means a fresh check. Use the calendar-day limits above only in isolated tests. An evidence age exactly equal to the limit is eligible. Reject unknown and future dates.

## Reproducing the checks

Run from cpa_app with the project environment and TEST_DATABASE_URL unset. Run python -m pytest -q tests/test_dt1.py for the twelve cases. The fixture creates a temporary SQLite database and demo policy, opens the three new sample folders through the signed-in API, and uses scripted agents and offline providers. The tests create fictional history only in test storage. Opening a sample from the normal workbench never creates a prior approval.

For regression testing run python -m pytest -q, then npm run typecheck and npm run build from workbench/frontend. Use an isolated Postgres instance for the distributed suite because its fixtures drop tables. Use a disposable S3 bucket for the object store check. Run openspec validate --all --strict --no-interactive from the repository root. Verify that the existing stack remains healthy before any rollout.

## Verification on 2026-12-18

- Local regression suite passed 547 tests with 10 environment-dependent skips.
- The twelve acceptance cases include API runs on 04, 05 and 06. The distributed parity test exercised the existing scripted workflow on samples 01 and 02. Separate Postgres parity and real S3 endpoint checks both passed.
- The packaged Linux checks passed 79 tests with 3 skips, plus 17 capability and architecture-view checks. Supply the repository AST.md and Compose file to Linux test containers. These are development inputs outside the runtime image.
- Frontend typecheck, production bundle and isolated Docker image build passed. The existing stack remained on its prior image. No live provider or external Credit submission was attempted.
