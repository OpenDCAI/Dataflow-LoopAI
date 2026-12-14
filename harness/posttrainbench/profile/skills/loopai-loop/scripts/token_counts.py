"""Count teacher-forced next-token hits from a causal LM forward pass."""


def token_counts(logits, labels, *, attention_mask=None, segments=None):
    """Return {name: (hits, tokens)} for a batch. Sum counts before dividing.

    Use unshifted [batch, length] completion labels (-100 outside targets).
    Optional segment masks are boolean tensors in label coordinates. Mark
    packed sequence starts as -100. Supply full [batch, length, vocab] logits.
    """
    if labels.ndim != 2 or logits.ndim != 3 or logits.shape[:2] != labels.shape:
        raise ValueError("Expected full causal logits aligned with unshifted labels")
    segments = segments or {}
    if "all" in segments:
        raise ValueError("'all' is reserved for the full supervision mask")
    masks = list(segments.values())
    if attention_mask is not None:
        masks.append(attention_mask)
    if any(mask.shape != labels.shape for mask in masks):
        raise ValueError("Masks must have the same shape as labels")

    target = labels[:, 1:].to(logits.device)
    valid = target.ne(-100)
    if attention_mask is not None:
        active = attention_mask.to(logits.device).bool()
        valid &= active[:, :-1] & active[:, 1:]
    # Drop the vocabulary dimension before masking. Never copy selected logits.
    correct = logits.detach()[:, :-1].argmax(-1).eq(target)

    def count(mask):
        return (int((correct & mask).sum()), int(mask.sum()))

    result = {"all": count(valid)}
    for name, region in segments.items():
        result[name] = count(valid & region[:, 1:].to(logits.device).bool())
    return result
