# Deploy Vistiqra on a personal budget

The proposed setup uses one Next.js project, one Python container, MongoDB Atlas and a private storage bucket. Start with free plans. Do not enable paid compute or overages to finish setup. Pricing and allowances can change.

## 1. Prepare the environment

Use one dedicated MongoDB database and one private bucket for production. Keep preview and local data separate. Create a [free Atlas cluster](https://www.mongodb.com/docs/atlas/getting-started/), a database user with read/write access to the Vistiqra database and a network access rule for the backend that connects to MongoDB. Only Next.js needs database access. Add your development IP for local testing. Confirm how your Vercel plan handles outbound addresses before changing the Atlas access list. Avoid opening the database to the internet.

Copy the connection string into `MONGODB_URI`. Include the database name, for example `mongodb+srv://USER:PASSWORD@CLUSTER/vistiqra?retryWrites=true&w=majority`. Encode special characters in credentials.

Create a new secret with the following command. Run it three times for three different values. Store each privately.

```sh
node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"
```

| Setting | Where it belongs |
| --- | --- |
| SERVICE_SECRET | Identical in Next.js and Python, at least 32 characters |
| BETTER_AUTH_SECRET | Next.js only |
| CRON_SECRET | Next.js only, for the cleanup job |

## 2. Reserve the web address

Import the GitHub repository in [Vercel](https://vercel.com/new). Select **Next.js**, root directory **apps/web** and Node.js 24. Use the standard install command and `npm run build`. The first build can show the landing page while secrets are pending. Copy the stable production origin, such as `https://your-project.vercel.app`. Use no trailing slash. Use that exact value for both BETTER_AUTH_URL and WEB_ORIGIN.

## 3. Deploy the document service

1. Create a [private Hugging Face storage bucket](https://huggingface.co/docs/hub/storage-buckets). Record its owner/name and create a token with access to read, write and delete those objects. Check the free allowance first.
2. Create a [Docker Space](https://huggingface.co/docs/hub/spaces-sdks-docker) with CPU Basic. The browser needs to reach its HTTPS endpoint. Keep all credentials in Space secrets. Upload the tracked contents of `services/api` at the Space root, with Dockerfile and README.md directly at the root. Never upload the workspace, local data or .env files. To prepare a clean ZIP from the project root run `git archive --format=zip --output=api.zip HEAD:services/api`. Extract the ZIP before uploading.
3. Set secrets **AI_API_KEY**, **SERVICE_SECRET** and **HF_TOKEN**. Set variables **HF_BUCKET** to owner/name, **WEB_ORIGIN** to the Vercel origin and **AI_PROVIDER**, **AI_TEXT_MODEL** and **AI_VISION_MODEL** from the root .env.example. Check that your [Groq account](https://console.groq.com/) still offers the selected models and accepts images on the vision model. An alternative OpenAI-compatible endpoint also needs its own base URL and model names.
4. Wait for the build. Visit the Space's direct `https://…hf.space/health` address and expect `{"ok":true}`. Copy just its origin into **API_URL** on Vercel. The health check tests HTTP availability. The first question downloads and initializes model weights.
5. Keep the Space at one replica with one Uvicorn worker. Its local disk is temporary. The service restores saved originals and extracted chunks from the private bucket and reconstructs Chroma and BM25 as needed. Verify a restart with a synthetic file before sharing the app.

## 4. Enable accounts

Set the variables from apps/web/.env.example on Vercel. Keep all secrets server-side. Add the database URI and the three generated secrets. Preserve the numeric defaults until you have measured actual usage.

- For Google, create a web OAuth client in [Google Cloud](https://console.cloud.google.com/). Register `https://your-project.vercel.app/api/auth/callback/google` and `http://localhost:3000/api/auth/callback/google` as redirect URIs. Copy GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET. Check the consent screen audience before giving recruiters the link. See [Better Auth’s Google guide](https://www.better-auth.com/docs/authentication/google).
- For email, verify a sender in [Brevo](https://help.brevo.com/hc/en-us/articles/208580669-FAQs-What-are-the-limits-of-the-Free-plan). Set EMAIL_FROM and BREVO_API_KEY. Both are required for email signup and recovery. Check an external inbox and its spam folder. Free sender addresses can be [rewritten by Brevo](https://help.brevo.com/hc/en-us/articles/14925263522578-Comply-with-Gmail-Yahoo-and-Microsoft-s-requirements-for-email-senders).
- Redeploy Vercel after editing variables. Test the stable production address. Preview URLs do not match production cookies or CORS.

## Background processing

Run both services together. Python calls the signed `POST /api/jobs` route at `WEB_ORIGIN`. Next.js calls `/wake` and `/ask` at `API_URL`. Use the final HTTPS origins in production so these requests do not redirect. The existing shared `SERVICE_SECRET` authenticates both directions. A browser login must not be required for server callbacks.

MongoDB holds one active job per chat. The Python process checks for work at startup, on new submissions and periodically when idle. While both services are reachable, processing continues without a browser. A sleeping or stopped service pauses progress until it wakes. An interrupted job claim can take up to five minutes to expire. Failed tasks offer a retry in the original chat.

## 5. Check the release

- Queue a question while indexing, switch to another chat and refresh. Reopen the original chat and check that only one answer was added and the other chat is unchanged.
- Open an incognito window, upload a PDF and a spreadsheet and verify an answer against its cited page. Try a missing fact. Confirm startup and a follow-up fit within the web request timeout.
- Open another private browser profile. Upload a different fact under the same filename. Verify retrieval and chat access remain separate.
- Choose Save chat and sign in in the same browser. Reopen from Recents after a Space restart. Verify Google, email verification, password reset and sign-out separately.
- Check the fourth file, size and page limits. Confirm a full account prompts for deletion instead of silently replacing a chat.
- Leave a guest chat idle for an hour. Access must expire. Check that the scheduled cleanup removes its files, extracted text and MongoDB record. Manual deletion should remove the same data.
- Deploy the Python service with `/detach` before updating the web app. Upload two test files to one chat and a copy of the first file to a second chat. Remove the first file from the first chat. Verify the original and mixed snapshots disappear from that chat’s storage, the remaining file answers questions and the second chat still opens. Removing an attachment keeps historical messages visible and starts a fresh model context.
- A storage failure leaves a pending removal in MongoDB. Reopening the chat or retrying removal resumes cleanup. The scheduled job also retries up to 100 pending file removals per run. Check `failedFiles` in its response. Chats detached before this feature have no pending removal record.

The Vercel job targets 03:00 UTC daily. [Hobby schedules run once per day](https://vercel.com/docs/schedules/cron-jobs/usage-and-pricing). Access ends at expiry, but physical deletion waits for a successful cleanup. The job processes at most 100 chats per run. Inspect pending counts and retry with an authenticated GET to /api/cleanup when needed. Locally there is no scheduler. Use the same endpoint with an Authorization header containing Bearer followed by the CRON_SECRET.

## Troubleshooting and rollback

| Symptom | What to check |
| --- | --- |
| Upload fails before processing | Check API_URL, WEB_ORIGIN, both copies of SERVICE_SECRET, Space status and bucket permissions. |
| Initial answer times out | Inspect Space memory and logs. Try a short text file first. Cold starts, switching chats and scans can be slow. |
| No sign-in providers | Configure the relevant pair of environment variables and redeploy. |
| Account works locally only | Check Atlas network access, production origin, OAuth redirect and email sender verification. |
| Limits or model errors | Check Groq token limits, available model IDs and storage usage. One question can make several model calls. |

Monitor free quotas for Atlas, storage, email, CPU and Groq. The app caps requests, not provider invoices. Reduce limits or suspend uploads if capacity is low. Do not upload sensitive data to the demo.

For rollback, promote the previous successful Vercel deployment and restore the matching services/api revision in the Space. Keep bucket and database backups separate. Check that saved chats still open before enabling traffic again.
