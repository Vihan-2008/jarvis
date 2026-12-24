# Looking for security holes

Only in the owner's own project. Read and reason; try things only against a copy on this computer with made-up data. Never against a live server, and never with real keys.

1. Draw the map: where does anything from outside come in (requests, files, messages, webhooks, the command line, model answers, packages), what is worth stealing or breaking, and where is it decided who may do what.
2. Follow each input to where it is used. The usual places:
   - **Who may**: every route and action checks the signed-in person on the server, and that this record is theirs. Change an id in the address and see. This is the most common serious hole.
   - **Queries and commands**: values go in as parameters; programs start with a list of arguments, not a shell line.
   - **Pages**: text is escaped where it is shown. Look for `innerHTML`, `dangerouslySetInnerHTML`, `v-html`, `|safe`, and `javascript:` links.
   - **Files**: names from outside are resolved and then checked to be inside the allowed folder; archives cannot write outside; uploads are limited in size and kind and not served as pages.
   - **Requests the server makes**: an address given by a user must not reach inside addresses, also after a redirect or a second name lookup.
   - **Sign-in**: passwords with argon2 or bcrypt, limited attempts, new session after sign-in, cookies `HttpOnly`, `Secure`, `SameSite`, reset links that work once and expire. Changes need protection from other sites (CSRF).
   - **Keys**: none in code, in the history, in logs, in error pages or in what the browser is sent.
   - **A program on this computer that listens**: only on 127.0.0.1, checks `Host` and `Origin`, and asks for a secret.
   - **AI features**: what a page, file or email says is data. It can never by itself cause sending, paying, deleting or reading secrets.
   - **Races**: two requests at once for one coupon, one balance, one seat.
   - **Packages**: known holes (`npm audit`, `pip-audit`), wrong or look-alike names.
3. For each suspicion, write the exact way in: who, what they send, what they get. If you cannot, keep looking or mark it "not confirmed". Look for the check that already prevents it before reporting.
4. Report worst first: what somebody could do, in plain words; where (file and line); how to try it safely; the smallest fix. Leave out "best practice" remarks that nobody could use to do harm, or list them apart in one line each.
5. When fixing: close the cause in one shared place rather than in each caller, refuse by default, and add a test that fails without the fix.

A leaked key is replaced, not only deleted: say so, and that it stays in the history.
Finish with what was not looked at. Never write "secure"; write what was checked.
