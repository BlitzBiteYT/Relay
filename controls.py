"""Inspect the live document and resolve user-approved control actions."""

import hashlib
import re
import secrets
from urllib.parse import urlsplit

import httpx
from playwright.async_api import Error

from engine import check
from recorder import site_permission
from services import create_mailbox


async def duckmail_permission(url):
    """Accept the existing marker or a TXT record on this exact HTTPS host."""
    parsed = urlsplit(url)
    host = parsed.hostname
    if (parsed.scheme != "https" or not host or parsed.netloc.lower() != host
            or not re.fullmatch(r"[a-z0-9.-]+[.][a-z]{2,}", host)):
        return False
    if await site_permission(url):
        return True
    name = "_relay-recorder." + host
    try:
        async with httpx.AsyncClient(timeout=4, follow_redirects=False) as client:
            reply = await client.get("https://dns.google/resolve",
                                     params={"name": name, "type": "TXT"})
            reply.raise_for_status()
            data = reply.json()
        return (data.get("Status") == 0 and not data.get("TC") and any(
            row.get("type") == 16 and row.get("name", "").rstrip(".").lower() == name
            and row.get("data") in ('"relay-duckmail=allow"', "relay-duckmail=allow")
            for row in data.get("Answer", [])
        ))
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        return False


class InboxError(ValueError):
    pass


# No input values are read. On selection, return the actual matching element,
# never a selector or coordinates supplied by the dashboard.
CHALLENGE = """el => {
  if (!el) return false;
  if (el.closest('.g-recaptcha,.h-captcha,.cf-turnstile,[data-captcha]')) return true;
  const node = el.closest('iframe,button,input,[role=button],[role=checkbox],label,a');
  if (!node) return false;
  return /captcha|turnstile|challenges[.]cloudflare[.]com|verify (you are |you're )?human|not a robot/i.test(
    [node.id,node.className,node.title,node.getAttribute('aria-label'),node.innerText,
     node.labels?.[0]?.innerText,node.matches('iframe') && node.src].join(' '));
}"""

SCAN = """wanted => {
  const challenge = """ + CHALLENGE + """;
  const selector = 'button, input:not([type=hidden]), textarea, select, a[href], ' +
    '[role=button], [role=link], [role=checkbox], [role=radio], [role=switch], ' +
    '[role=tab],[role=menuitem],[role=menuitemcheckbox],[role=menuitemradio],[role=option],'+
    '[aria-pressed],[aria-haspopup],[tabindex="0"][onclick],label[for],iframe,'+
    '[role=combobox], [role=textbox], [contenteditable=true], summary';
  const boxes = [];
  for (const el of document.querySelectorAll(selector)) {
    if (el.matches('iframe') && !challenge(el)) continue;
    if (el.matches('label') && !el.control?.matches('input:is([type=checkbox],[type=radio]):enabled')) continue;
    if (el.matches(':disabled, input[type=file]') ||
        el.closest('[inert],[aria-disabled=true]') ||
        !el.checkVisibility({opacityProperty:true,visibilityProperty:true})) continue;
    const r = el.getBoundingClientRect();
    let x = Math.max(0,r.left), y = Math.max(0,r.top);
    let right = Math.min(innerWidth,r.right), bottom = Math.min(innerHeight,r.bottom);
    for (let p=el.parentElement; p && p!==document.body; p=p.parentElement) {
      const s=getComputedStyle(p), rect=p.getBoundingClientRect();
      if (s.overflowX!=='visible') { x=Math.max(x,rect.left); right=Math.min(right,rect.right); }
      if (s.overflowY!=='visible') { y=Math.max(y,rect.top); bottom=Math.min(bottom,rect.bottom); }
    }
    if (right-x<2 || bottom-y<2) continue;
    const front = document.elementFromPoint((x+right)/2,(y+bottom)/2);
    if (!front || front.closest(selector)!==el) continue;
    const path = [];
    for(let n=el; n; n=n.parentElement) {
      if(n.id && document.querySelectorAll('#'+CSS.escape(n.id)).length===1){
        path.unshift('#'+CSS.escape(n.id)); break;
      }
      path.unshift(n.localName+':nth-child('+(Array.prototype.indexOf.call(n.parentNode.children,n)+1)+')');
    }
    const tag=el.localName, type=el.type || el.getAttribute('role') || tag;
    const field = tag==='textarea'||el.isContentEditable||
      (tag==='input' && ['text','email','password','search','tel','url','number'].includes(type));
    const kind=challenge(el)?'captcha':tag==='select'?'select':field?'field':'button';
    const name=(el.getAttribute('aria-label') || el.labels?.[0]?.innerText ||
      el.placeholder || (kind==='button' && el.innerText) || el.name || type).trim().slice(0,80);
    const options=kind==='select'?Array.from(el.options,(o,index)=>({
      index,label:o.label.slice(0,80),disabled:o.matches(':disabled')
    })).slice(0,300):[];
    const key=JSON.stringify([location.href,path,tag,type,el.name,name,el.getAttribute('href'),options]);
    if(wanted!==null) {
      if(key===wanted) return el;
      continue;
    }
    // Keep the original identity for existing recordings.
    const display = name === type && kind === 'button' && (el.title || el.getAttribute('alt') ||
      (el.matches('input:is([type=button],[type=submit],[type=reset])') && el.value));
    const copy = kind==='button' && (/^copy(?: |$)/i.test(name) || el.matches('[data-clipboard-text],[data-clipboard-target]'));
    boxes.push({copy,key,x,y,w:right-x,h:bottom-y,kind,name:display ? display.slice(0,80) : name,type,options,
      password:tag==='input' && type==='password' && !el.readOnly,
      email:field && !el.readOnly && ['text','email'].includes(type)});
  }
  return wanted===null ? boxes : null;
}"""


class Controls:
    def __init__(self, page, data):
        self.page = page
        self.data = data
        self.origin = urlsplit(page.url)[:2]
        self.run_mail = None
        self.current_mail = data.get("mail") if data else None
        self.email = f"relay-{secrets.token_hex(12)}@relay.test"

    async def scan(self):
        if urlsplit(self.page.url)[:2] != self.origin or self.origin[0] != "https":
            return {}
        controls = {}
        for box in await self.page.evaluate(SCAN, None):
            key = box.pop("key")
            ident = hashlib.sha256(key.encode()).hexdigest()
            controls[ident] = (key, dict(box, id=ident))
        return controls

    async def boxes(self):
        try:
            return [box for _, box in (await self.scan()).values()]
        except Error:
            return []  # A new document is loading.

    async def apply(self, event):
        selected = (await self.scan()).get(event["id"])
        check(selected, "Control changed. Select it again.")
        key, box = selected
        action = event["action"]
        handle = await self.page.evaluate_handle(SCAN, key)
        try:
            el = handle.as_element()
            check(el and self.page.url == event["url"], "Page changed. Select again.")
            if action == "copyReport":
                check(box["copy"] and self.data.get("smtp"))
                # Only inspect the selected control. Never read an ambient clipboard.
                text = await el.evaluate("""button => {
                    const declared = button.getAttribute('data-clipboard-text');
                    if (declared !== null) return declared;
                    const selector = button.getAttribute('data-clipboard-target');
                    if (!selector) return '';
                    let target;
                    try { target = document.querySelector(selector); } catch { return ''; }
                    if (!target || target.matches('input,textarea,[contenteditable]') ||
                        !target.checkVisibility({opacityProperty:true,visibilityProperty:true})) return '';
                    return target.innerText || '';
                }""")
                await el.click(timeout=2500)
                return text if reviewable(text) else ""
            elif action == "promptCode":
                check(box["kind"] == "field" and box["type"] in ("text", "tel", "number"))
                await el.fill(event["value"], timeout=2500)
            elif action == "freshDuck":
                check(box["email"])
                if self.run_mail is None:
                    if not await duckmail_permission(self.page.url):
                        raise InboxError(f"DNS opt-in missing or unavailable. Set TXT _relay-recorder.{urlsplit(event['url']).hostname} to relay-duckmail=allow.")
                    try:
                        self.run_mail = await create_mailbox("DuckMail", "Dm7" + secrets.token_urlsafe(24))
                    except ValueError as exc:
                        raise InboxError(str(exc)) from None
                check(self.page.url == event["url"], "Page changed. Select again.")
                await el.fill(self.run_mail["address"], timeout=2500)
                self.current_mail = self.run_mail
            elif action in ("email", "mail"):
                check(box["email"])
                mail = self.data.get("mail")
                check(action == "email" or mail, "Connect a temporary mailbox first.")
                await el.fill(self.email if action == "email" else mail["address"], timeout=2500)
                self.current_mail = mail
            elif action == "password":
                check(box["password"] and event["vault"] in self.data["vault"],
                      "Select an existing password and a password field.")
                await el.fill(self.data["vault"][event["vault"]]["secret"], timeout=2500)
            elif action == "select":
                index = event["index"]
                check(box["kind"] == "select" and type(index) is int and
                      0 <= index < len(box["options"]) and not box["options"][index]["disabled"])
                await el.select_option(index=index, timeout=2500)
            else:
                check((box["kind"] == "button" and action in ("click", "submit", "next", "toggle"))
                      or (box["kind"] == "field" and action == "focus"))
                await el.click(timeout=2500)
        finally:
            await handle.dispose()


def reviewable(text):
    """Reject common credentials, invisible overrides and oversized drafts."""
    return (isinstance(text, str) and 0 < len(text) <= 4096 and bool(text.strip())
            and not re.search(r"(?i)password|api[ _-]?key|bearer |private key|secret|access.token|"
                              r"verification code|one.time.code|[a-z0-9_/-]{28,}|^ *[0-9]{4,10} *$|"
                              r"[\x00-\x08\x0b\x0c\x0e-\x1f\u202a-\u202e\u2066-\u2069]", text))


def control_event(raw):
    check(isinstance(raw["id"], str) and len(raw["id"]) == 64)
    action = raw["action"]
    check(isinstance(action, str) and len(action) <= 12)
    event = dict(type="control", id=raw["id"], action=action)
    if action == "password":
        check(isinstance(raw["vault"], str))
        event["vault"] = raw["vault"]
    if action == "select":
        event["index"] = raw["index"]
    return event
