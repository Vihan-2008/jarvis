# JARVIS's own voice

`jarvis.safetensors` and `jarvis-small.safetensors` hold the same voice for the two sizes of engine
(`jcc/ownvoice.py`). It is an original voice, made for JARVIS by blending three openly licensed voices published by
Kyutai for Pocket TTS, two parts of the first and one of each of the others. It is not a copy of any one person.

| Voice | From | Licence |
|---|---|---|
| charles | VCTK corpus, University of Edinburgh (CSTR) | CC BY 4.0 |
| paul | VCTK corpus, University of Edinburgh (CSTR) | CC BY 4.0 |
| stuart_bell | Voice-Zero | CC0 |

The blend is a change made by the JARVIS project; it may be used under CC BY 4.0, with this credit.

The engine and its models are by [Kyutai](https://github.com/kyutai-labs/pocket-tts): the program under the MIT licence,
the models under CC BY 4.0. They are not in this repository; JARVIS downloads them once. Kyutai asks that they are never
used to imitate a person without their consent, or to deceive anyone.
