import { useSession } from "../lib/session";

interface Section {
  heading: string;
  body?: string;
  list?: string[];
}

/**
 * The policy is generated from the deployment's real configuration, so it can
 * never describe a capability this build does not have. Publishing and AI
 * paragraphs only appear when those features are actually enabled.
 */
function buildSections(publishEnabled: boolean, aiEnabled: boolean): Section[] {
  const collect: string[] = [
    "Your LinkedIn OpenID Connect profile: subject identifier, name, given and family name, profile photo URL, locale, and email address if LinkedIn shares one.",
    "The text you paste or upload: your own profile notes, voice guide, and the Connections.csv file that LinkedIn lets you export yourself.",
    "Technical session data: a hashed session identifier, a hashed IP address, and your browser's user-agent string.",
  ];
  if (publishEnabled) {
    collect.push(
      "An access token that lets the app publish posts you explicitly approve — nothing else.",
    );
  } else {
    collect.push(
      "A sign-in token only. Publishing is not enabled on this deployment, so no publish permission is requested or used.",
    );
  }

  const controls: string[] = [
    "Delete your account and all associated data. Deletion revokes any LinkedIn token and ends every session. There is no grace period and no backup copy kept.",
    "Disconnect LinkedIn at any time; if publishing is enabled, it stops immediately.",
  ];
  if (publishEnabled) {
    controls.unshift("Preview every post with its character count before anything is published.");
  }

  const sections: Section[] = [
    {
      heading: "What this app is",
      body: "LinkedIn Copilot is a drafting and reminder tool for your own LinkedIn activity. It is operated as a free service and is not affiliated with, endorsed by, or sponsored by LinkedIn Corporation.",
    },
    { heading: "What we collect", list: collect },
    {
      heading: "What we never collect",
      list: [
        "Other people's profiles, connections, messages or activity.",
        "Your LinkedIn password. Sign-in happens on LinkedIn's own domain.",
        "Data from scraping, browser automation or any unofficial LinkedIn interface.",
      ],
    },
    {
      heading: "Why we hold it",
      body: publishEnabled
        ? "To sign you in, keep your session secure, generate drafts from the context you supply, and publish posts you approve. Nothing is used to train models, and nothing is sold or shared with advertisers."
        : "To sign you in, keep your session secure, and generate drafts from the context you supply. Nothing is used to train models, and nothing is sold or shared with advertisers.",
    },
    {
      heading: "Where it lives",
      body: "Account data is stored in a managed Postgres database. Any LinkedIn access token and any AI provider key you provide are encrypted at rest with a key held only by the server. Request logs redact tokens, cookies and API keys.",
    },
    {
      heading: "How long we keep it",
      body: "Account data is kept until you delete your account. Raw CSV imports are discarded as soon as they are parsed into structured records. AI usage events are kept for 30 days, then deleted by a scheduled cleanup job. Sessions expire after 30 days of inactivity and never last longer than 90 days.",
    },
    { heading: "Your controls", list: controls },
  ];

  if (aiEnabled) {
    sections.push({
      heading: "AI processing",
      body: "Drafts are generated through the AI provider you choose and configure with your own key. Only the text needed for the draft is sent — never your access token, email or session data. Your key is encrypted at rest and used only for your requests. Prompts and responses are never logged.",
    });
  } else {
    sections.push({
      heading: "AI processing",
      body: "AI drafting is turned off on this deployment. Everything else works without it, and no text is sent to any AI provider.",
    });
  }

  sections.push(
    {
      heading: "Cookies",
      body: "We set one first-party session cookie. It is HttpOnly, Secure in production, SameSite=Lax, and contains a random identifier — never your profile or token. There are no analytics or advertising cookies.",
    },
    {
      heading: "Contact",
      body: "For privacy requests or questions, use the contact address published on the app's landing page. We answer deletion and export requests within 30 days, usually much sooner.",
    },
  );

  return sections;
}

export function Privacy() {
  const { config } = useSession();
  const sections = buildSections(
    config?.publish_enabled ?? false,
    config?.ai_enabled ?? false,
  );

  return (
    <article className="mx-auto max-w-3xl space-y-8">
      <header className="space-y-3">
        <h1 className="text-3xl font-bold tracking-tight">Privacy policy</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Plain language, no dark patterns. Last updated 4 December 2026.
        </p>
      </header>

      {sections.map((section) => (
        <section key={section.heading} className="space-y-3">
          <h2 className="text-xl font-semibold">{section.heading}</h2>
          {section.body ? (
            <p className="text-slate-600 dark:text-slate-300">{section.body}</p>
          ) : null}
          {section.list ? (
            <ul className="list-disc space-y-1 pl-6 text-slate-600 dark:text-slate-300">
              {section.list.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          ) : null}
        </section>
      ))}
    </article>
  );
}
