# packaged-intelligence (Python SDK)

Standard library only. See the repository's `docs/` folder for the full guide:
`docs/quickstart-python.md` and `docs/reference-python.md`.

```python
import packaged_intelligence as pi

ai = pi.connect(app_id="my-app", bundle_dir="path/to/pi")
print(ai.chat("Say hello in five words."))
```
