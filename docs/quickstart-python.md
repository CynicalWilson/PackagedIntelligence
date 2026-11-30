# Quickstart: Python

You need Windows x64, Python 3.9 or newer, and a bundle (the `pi` folder). No pip packages are required.

## 1. Get a bundle

Either copy a built `pi` folder from a release, or build one ([building.md](building.md)):

```powershell
python tools\build_bundle.py --out dist\pi    # downloads runtimes and models once (3.45 GB), builds pi-host
```

Pass `--model main=… --model draft=…` only to build from model files you already have (offline builds).

## 2. Install the SDK

```powershell
pip install .\sdk\python          # or copy sdk/python/packaged_intelligence into your project
```

## 3. Connect

```python
import packaged_intelligence as pi

ai = pi.connect(app_id="my-app", bundle_dir=r"dist\pi")
print(ai.backend)        # 'cuda', 'vulkan' or 'cpu'
```

The first `connect` on a PC copies about 3.5 GB into the shared store and starts the host. That takes
10-20 seconds, mostly disk speed. Later connects take a few milliseconds if the host is already running, or about 2 seconds to start it.

`app_id` is any stable id for your app. Keep it the same across versions: it is how the store knows the model
is still in use when another app is uninstalled.

If you ship your app with the bundle at `<your app folder>\pi`, you can leave `bundle_dir` out; the SDK looks
there and in the `PI_BUNDLE` environment variable.

## 4. Use it

```python
# Free text
line = ai.chat("Can you fix my sword before nightfall?",
               system="You are Brenna, a gruff blacksmith. Reply in one short sentence.",
               max_tokens=60)

# Streaming, for typewriter-style dialogue
for piece in ai.chat("Tell me about the old mine.", stream=True):
    print(piece, end="", flush=True)

# Structured data: the reply always matches the schema
invoice = ai.json("Invoice from Hoffmann GmbH. Amount due: 1.249,50 EUR.",
                  {"type": "object",
                   "properties": {"vendor": {"type": "string"}, "total": {"type": "number"},
                                  "currency": {"type": "string", "enum": ["EUR", "USD", "GBP"]}},
                   "required": ["vendor", "total", "currency"]},
                  system="Extract the invoice fields.")
# {'vendor': 'Hoffmann GmbH', 'total': 1249.5, 'currency': 'EUR'}

# Decisions and classification in one forward pass
c = ai.choose("The player insulted the guard captain in front of his men. What does the captain do?",
              ["Laughs it off", "Arrests the player", "Offers the player a drink", "Ignores it"])
print(c.option, c.probability)       # Arrests the player 0.99

# Questions about a document, with an exact "not found"
manual = open("manual.txt", encoding="utf-8").read()
ai.answer("How long is the warranty?", manual)        # 'The warranty covers two years ...'
ai.answer("What colour is it?", manual)               # 'NOT_IN_DOCUMENT'

# Function calling; "Friday" is turned into a real date before the model sees it
tools = [{"type": "function", "function": {
    "name": "create_reminder", "description": "Create a reminder",
    "parameters": {"type": "object",
                   "properties": {"text": {"type": "string"}, "date": {"type": "string", "description": "YYYY-MM-DD"}},
                   "required": ["text", "date"]}}}]
for call in ai.call_tools("Remind me to call the dentist on Friday", tools):
    print(call.name, call.arguments)   # create_reminder {'text': 'Call the dentist', 'date': '2026-12-04'}
```

## 5. Handle errors

```python
try:
    ai = pi.connect(app_id="my-app", bundle_dir="pi")
except pi.HostUnavailable as e:
    # bundle missing, model not installed, or the host could not start; the message says which
    disable_ai_features(str(e))
```

During use, a crashed or restarted host is handled for you: the client reconnects once and retries.
`pi.RequestFailed` means the server rejected a request (for example a prompt longer than the context).

## Next

- [Using Gemma well](prompting-gemma.md): what to ask it and what to do in code instead
- [Python reference](reference-python.md): every function and option
- [Shipping your app](shipping.md): put the bundle into your installer
