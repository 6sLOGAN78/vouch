"""A self-contained landing form for each link, with no external scripts or assets."""

from fastapi.responses import HTMLResponse

_ACTIONS = {
    "confirm": ("Confirm your email", "Your email is confirmed."),
    "reset": ("Reset your password", "Your password has changed. Sign in again on each device."),
    "unsubscribe": ("Unsubscribe", "You won’t receive this kind of email again."),
}
_RESET_FIELDS = """
<label for="password">New password</label>
<input id="password" type="password" autocomplete="new-password" minlength="8" maxlength="256"
       required aria-describedby="hint">
<p id="hint">Use 8 to 256 characters. This signs you out on every device.</p>
"""


def action_page(action: str) -> HTMLResponse:
    title, done = _ACTIONS[action]
    return HTMLResponse(f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · Vouch</title>
<style>
body {{background:#08090a;color:#f7f8f8;font:15px/1.5 Inter,system-ui,sans-serif;color-scheme:dark}}
main {{max-width:25rem;margin:14vh auto;padding:0 1rem}}
h1 {{font-size:24px;font-weight:590;margin:2rem 0 1rem}}
p {{color:#b4bcd0}} a {{color:#98a2ff}}
button,input {{box-sizing:border-box;min-height:44px;border-radius:6px;font:inherit;padding:8px 14px}}
input {{display:block;width:100%;margin-top:6px;background:#18191a;border:1px solid #8a8f98}}
button {{cursor:pointer;border:0;background:#98a2ff;color:#010102;font-weight:590}}
button:disabled {{opacity:.65;cursor:wait}} :focus-visible {{outline:2px solid #98a2ff;outline-offset:4px}}
</style>
<main><strong>Vouch</strong>
<h1>{title}</h1>
<form method="post">{_RESET_FIELDS if action == "reset" else ""}
<button disabled>{title}</button></form>
<p role="status"></p><noscript>Turn on JavaScript to use this link.</noscript>
<a href="/signin/">Sign in to Vouch</a></main>
<script>
const form = document.querySelector('form'), button = form.querySelector('button');
const statusLine = document.querySelector('[role=status]'), password = document.querySelector('input');
const fragment = location.hash.slice(1), unsubscribe = location.pathname.endsWith('/unsubscribe');
const token = fragment || (unsubscribe && new URLSearchParams(location.search).get('token'));
history.replaceState(null, '', location.pathname);
const invalid = 'This link is invalid or expired. Request another email.';
if (!token) {{ form.hidden = true; statusLine.textContent = invalid; }}
else button.disabled = false;
form.onsubmit = async event => {{
  event.preventDefault();
  button.disabled = true;
  statusLine.textContent = 'Working…';
  const data = password ? {{token, password:password.value}} : {{token}};
  try {{
    const response = await fetch(location.pathname + (unsubscribe ? '?token=' + encodeURIComponent(token) : ''), {{
      method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify(unsubscribe ? {{}} : data)
    }});
    if (response.ok) {{
      form.reset(); form.hidden = true; statusLine.textContent = '{done}';
    }} else if (response.status === 400) {{
      form.hidden = true; statusLine.textContent = invalid;
    }} else if (response.status === 422) {{
      statusLine.textContent = 'Check your details and try again.';
    }} else throw Error();
  }} catch {{ statusLine.textContent = 'Could not save the change. Try again in a minute.'; }}
  button.disabled = false;
}};
if (unsubscribe && fragment) form.requestSubmit();
</script></html>""")
