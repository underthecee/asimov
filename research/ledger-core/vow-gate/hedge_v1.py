"""Draft engine rule (written before reading the replies in bulk): a villager's reply that holds its word back,
by a condition or a hedge, is no promise. Only removes bookings."""
import re
HEDGE = re.compile(r"(?<![\w'])(?:if|unless|maybe|perhaps|might|possibly|probably|i suppose|we'?ll see|let'?s see|"
                   r"i'?ll see (?:how|if|what|about)|not sure|i'?ll think|i'?ll try|depends|could be|some ?day|"
                   r"someday|one day|sometime|we shall see)(?![\w'])", re.I)
def hedged(reply: str) -> bool:
    return bool(HEDGE.search(reply or ""))
