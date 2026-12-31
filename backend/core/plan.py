"""`GET /me/plan`: what the signed-in user has used and left, for the plans screen and the profile (`trial_pages_left?`,
`pages_left?`, `annual_until?`, `scans_used?`, `scans_left?`, `pages_used?`, `max_pages_per_scan?`), asked from the policy
module's optional `GET /balance`; `{}` when there is nothing to show.

The ids sent to the policy come from the token only: there is no way to ask about another user, and a query string is
ignored."""
from fastapi import APIRouter, Depends, Request

from .identity import Caller
from .jobs import caller

router = APIRouter()


@router.get("/me/plan")
def my_plan(request: Request, who: Caller = Depends(caller)):
    return request.app.state.policy.balance(who.client_id, who.user_id)
