"""Ex-date mechanics. Ratios and cash amounts are expressed per PRE-event parent share."""
from dataclasses import dataclass
import re

@dataclass(frozen=True)
class Terms:
    parent: float = 1.
    rights: float = 0.
    subscription: float = 0.
    child_value: float = 0.

    def reference(self, previous):
        # Fully subscribed theoretical ex-rights price, accounting for contributed cash.
        return (previous + self.rights*self.subscription - self.child_value)/(self.parent+self.rights)

    def holdings(self, old_shares, exercise=False):
        return (old_shares*(self.parent + (self.rights if exercise else 0)),
                -old_shares*self.rights*self.subscription if exercise else 0,
                old_shares*self.child_value,
                0 if exercise else old_shares*self.rights)

def combine_legs(split=1., bonus=0., rights=0., subscription=0.,
                 child_ratio=0., child_price=None, rights_basis="old", child_basis="old"):
    """bonus is per post-split share. Rights/child basis must follow the notice."""
    if min(split,1+bonus)<=0 or min(rights,subscription,child_ratio)<0:
        raise ValueError("Invalid event terms")
    parent=split*(1+bonus)
    basis={"old":1., "post_split":split, "post_bonus":parent}
    if child_ratio and child_price is None:
        raise ValueError("Child valuation required")
    return Terms(parent,rights*basis[rights_basis],subscription,
                 child_ratio*basis[child_basis]*(child_price or 0.))

def parent_legs(subject):
    s=subject.lower()
    spl=re.search(r'spl(?:i)?t|sub-division',s)
    split=1.
    if spl:
        nums=re.findall(r'\b(?:rs|re|inr)\.?\s*(\d+(?:\.\d+)?)',s[spl.start():])
        if len(nums)<2: raise ValueError(subject)
        split=float(nums[0])/float(nums[1])
    bonus=re.search(r'bonus\s*[-:]?\s*(\d+)\s*:\s*(\d+)',s)
    return split,(1+int(bonus[1])/int(bonus[2]) if bonus and "debenture" not in s else 1.)
