"""Text normalisation shared by training and inference.

Every model is trained on ``normalise(text)``, so the analyzer must call the
same function on live comments before predicting.
"""
import html
import re

USER_TOKEN = "@user"
URL_TOKEN = "<url>"

_TAG = re.compile(r"</?[a-zA-Z][^<>]{0,60}>")  # e.g. <br />, <a href=...>; not "<3"
_URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_MENTION = re.compile(r"@\w+")
_REPEATED_USER = re.compile(r"(?:@user\s*){2,}")
_REPEATED_URL = re.compile(r"(?:<url>\s*){2,}")
_SPACE = re.compile(r"\s+")
# OLID already replaced links with the bare word "URL"; only used for that dataset.
_OLID_URL = re.compile(r"\bURL\b")


def normalise(text: str, olid: bool = False) -> str:
    """Lower-risk cleanup: unescape HTML, mask mentions/links, squeeze spaces.

    Case is left alone (the vectoriser lowercases). Tamil script is untouched.
    """
    if not isinstance(text, str):
        return ""
    t = html.unescape(text)
    t = _TAG.sub(" ", t)
    if olid:
        t = _OLID_URL.sub(URL_TOKEN, t)
    t = _URL.sub(URL_TOKEN, t)
    t = _MENTION.sub(USER_TOKEN, t)
    t = _REPEATED_USER.sub(USER_TOKEN + " ", t)
    t = _REPEATED_URL.sub(URL_TOKEN + " ", t)
    return _SPACE.sub(" ", t).strip()
