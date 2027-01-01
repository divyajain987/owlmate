# Setting up an AWS account for OwlMate (first time)

This gets you from no AWS account to a working `aws` command on your Mac, set up safely for OwlMate.
It takes about 30–45 minutes, mostly waiting for emails and verification. Do it once; both the
[test server](deploy-test-server.md) and the [production cluster](deploy-aws.md) use it.

What you'll end up with:

- An AWS account whose all-powerful **root** login is protected with MFA and kept for emergencies only.
- A **budget alert**, so a surprise bill can't build up silently.
- A day-to-day **admin user** that signs in through a browser (IAM Identity Center). No long-lived
  access keys are stored on your Mac.
- A CLI profile named **`owlmate`**, kept apart from any other AWS profiles you have.

---

## 1. Create the AWS account

1. Go to [aws.amazon.com](https://aws.amazon.com) → **Create an AWS account**.
2. Use an email address you'll keep for years; it becomes the root login. Name the account, for
   example, `owlmate`.
3. Enter contact details, a payment card (needed even for free use; AWS may place a small temporary
   charge to verify it), and verify your phone.
4. If asked to choose a plan, the **Free plan** is fine to start: it comes with credits for new accounts.
   You can upgrade later from the Billing console. Pick **Basic support** (free).
5. Sign in to the console as the root user (email + password).

## 2. Protect the root user with MFA

Top-right account menu → **Security credentials** → **Multi-factor authentication (MFA)** → **Assign MFA
device**. Use a passkey or an authenticator app (Google Authenticator, 1Password, Authy…).

From now on, use root only for account-level tasks (billing, closing the account). Never create access
keys for root.

## 3. Add a budget alert

**Billing and Cost Management** → **Budgets** → **Create budget** → **Use a template** → **Monthly cost
budget**. Set it to, say, **US$30** (the test server costs about $20–25 a month) and enter your email.
AWS emails you when actual or forecast spend crosses it.

Also worth a look: **Billing → Free Tier** (or **Credits**) shows what your account gets for free.

## 4. Pick the region

In the console's top bar, set the region to **Asia Pacific (Mumbai) `ap-south-1`**. OwlMate's settings use
it by default. If you pick another region, use the same one everywhere below and in `config.env`.

## 5. Create your day-to-day admin user (IAM Identity Center)

1. Search the console for **IAM Identity Center** → **Enable**. If it offers a choice, pick the
   organization option (recommended); it costs nothing.
2. **Users** → **Add user**: a username (for example your first name), your email, then **Next** through
   to **Add user**. You'll get an invitation email.
3. **Permission sets** → **Create permission set** → **Predefined** → **AdministratorAccess** → keep the
   defaults, but set **Session duration** to **8 hours** → **Create**.
4. **AWS accounts** → tick your account → **Assign users or groups** → **Users** → your user → **Next** →
   tick **AdministratorAccess** → **Submit**.
5. Open the invitation email → **Accept invitation** → set a password → set up MFA for this user too.
6. On the **Settings** (or **Dashboard**) page of IAM Identity Center, copy the **AWS access portal URL**
   (it looks like `https://d-xxxxxxxxxx.awsapps.com/start`). You need it in step 7.

Administrator access is the simplest for a personal account: the deploy creates networks, servers, IAM
roles and secrets. You can narrow it later.

## 6. Install a current AWS CLI on your Mac

```bash
brew upgrade awscli
```

```bash
brew link --overwrite awscli
```

```bash
aws --version
```

It should say `aws-cli/2.2x` or newer, from `/usr/local/bin/aws` or `/opt/homebrew/bin/aws`. If it still
shows an old version, check `which -a aws`: an older copy earlier in your `PATH` (for example an `asdf`
shim) takes priority, so remove it or put Homebrew's first.

## 7. Connect the CLI to your account (`aws configure sso`)

```bash
aws configure sso
```

Answer the prompts like this:

| Prompt | Answer |
|---|---|
| SSO session name | `owlmate` |
| SSO start URL | the AWS access portal URL from step 5.6 |
| SSO region | `ap-south-1` (the region where you enabled IAM Identity Center) |
| SSO registration scopes | press Enter (default) |

A browser opens: sign in as your Identity Center user (not root) and click **Allow**. Back in the
terminal:

| Prompt | Answer |
|---|---|
| Account / role | your account, `AdministratorAccess` (picked automatically if it's the only one) |
| Default client Region | `ap-south-1` |
| CLI default output format | `json` |
| Profile name | **`owlmate`** (not `default`, so other AWS setups on this Mac stay untouched) |

Check it works:

```bash
aws sts get-caller-identity --profile owlmate
```

You should see your 12-digit account ID and an ARN ending in `AdministratorAccess/<your-user>`.

## 8. Signing in again later

The sign-in lasts for the session duration (8 hours). When it expires, the scripts say there are no
working credentials. Sign in again with:

```bash
aws sso login --profile owlmate
```

The OwlMate scripts use this profile automatically: `AWS_PROFILE=owlmate` is in
`deploy/ec2/config.env` (and `deploy/aws/config.env`), and `up.sh --preflight` prints the account it is
using before it changes anything.

---

## Safety habits

- Root has MFA and no access keys; sign in as root only for billing and account settings.
- Never paste AWS keys, passwords or the Anthropic key into chats, code or files in the repo. The
  OwlMate scripts never need them typed anywhere except their own hidden prompts.
- Keep the budget alert. If you stop testing for a while, tear the server down
  (`deploy/ec2/down.sh --confirm owlmate-test`). The data is snapshotted first, and a snapshot costs cents.
