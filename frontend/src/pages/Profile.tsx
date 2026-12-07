import { useEffect, useState, type FormEvent } from "react";

import { ErrorState, Loading } from "../components/States";
import { api, type ProfileEducation, type ProfileExperience, type UserProfile } from "../lib/api";

const inputClass =
  "min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100";
const labelClass = "block text-sm font-medium text-slate-700 dark:text-slate-300";
const secondaryButton =
  "inline-flex min-h-11 items-center justify-center rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800";
const smallButton =
  "inline-flex min-h-9 items-center justify-center rounded-md px-2 text-xs font-medium text-red-700 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-950/40";

interface ExperienceRow {
  title: string;
  company: string;
  dates: string;
  highlights: string;
}

interface EducationRow {
  institution: string;
  degree: string;
  dates: string;
}

function toExperienceRows(profile: UserProfile): ExperienceRow[] {
  return profile.experience.map((item: ProfileExperience) => ({
    title: item.title ?? "",
    company: item.company ?? "",
    dates: item.dates ?? "",
    highlights: (item.highlights ?? []).join("\n"),
  }));
}

function toEducationRows(profile: UserProfile): EducationRow[] {
  return profile.education.map((item: ProfileEducation) => ({
    institution: item.institution ?? "",
    degree: item.degree ?? "",
    dates: item.dates ?? "",
  }));
}

export function Profile() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const [summary, setSummary] = useState("");
  const [skillsText, setSkillsText] = useState("");
  const [experience, setExperience] = useState<ExperienceRow[]>([]);
  const [education, setEducation] = useState<EducationRow[]>([]);
  const [achievementsText, setAchievementsText] = useState("");
  const [linkedinUrl, setLinkedinUrl] = useState("");
  const [portfolioUrl, setPortfolioUrl] = useState("");

  const [saving, setSaving] = useState(false);
  const [savedMessage, setSavedMessage] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    try {
      const profile = await api.getProfile();
      setSummary(profile.summary);
      setSkillsText(profile.skills.join(", "));
      setExperience(toExperienceRows(profile));
      setEducation(toEducationRows(profile));
      setAchievementsText(profile.achievements.join("\n"));
      setLinkedinUrl(profile.linkedin_url);
      setPortfolioUrl(profile.portfolio_url);
      setError(null);
    } catch (caught) {
      setError(caught);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function updateExperience(index: number, patch: Partial<ExperienceRow>) {
    setExperience((rows) => rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  }

  function updateEducation(index: number, patch: Partial<EducationRow>) {
    setEducation((rows) => rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setSavedMessage(null);
    setSaveError(null);
    try {
      const updated = await api.updateProfile({
        summary: summary.trim(),
        skills: skillsText
          .split(",")
          .map((skill) => skill.trim())
          .filter(Boolean),
        experience: experience
          .filter((row) => row.title.trim() || row.company.trim() || row.highlights.trim())
          .map((row) => ({
            title: row.title.trim(),
            company: row.company.trim(),
            dates: row.dates.trim(),
            highlights: row.highlights
              .split("\n")
              .map((line) => line.trim())
              .filter(Boolean),
          })),
        education: education
          .filter((row) => row.institution.trim() || row.degree.trim())
          .map((row) => ({
            institution: row.institution.trim(),
            degree: row.degree.trim(),
            dates: row.dates.trim(),
          })),
        achievements: achievementsText
          .split("\n")
          .map((line) => line.trim())
          .filter(Boolean),
        linkedin_url: linkedinUrl.trim(),
        portfolio_url: portfolioUrl.trim(),
      });
      setSummary(updated.summary);
      setSkillsText(updated.skills.join(", "));
      setSavedMessage("Profile saved. New drafts will use this version.");
    } catch (caught) {
      setSaveError(caught instanceof Error ? caught.message : "Could not save your profile.");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return <Loading label="Loading your profile…" />;
  }
  if (error !== null) {
    return <ErrorState error={error} onRetry={() => void load()} />;
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight">Profile</h1>
        <p className="max-w-2xl text-slate-600 dark:text-slate-300">
          Everything here is entered by you, not generated. Drafts draw only from this profile, and any
          gap between a job's requirements and these details is shown explicitly.
        </p>
      </header>

      <section aria-labelledby="summary-heading" className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <h2 id="summary-heading" className="text-lg font-semibold">
          Summary and skills
        </h2>
        <div>
          <label htmlFor="profile-summary" className={labelClass}>
            Professional summary
          </label>
          <textarea
            id="profile-summary"
            rows={4}
            value={summary}
            onChange={(event) => setSummary(event.target.value)}
            placeholder="A short, factual summary of what you do."
            className={`${inputClass} mt-1`}
          />
        </div>
        <div>
          <label htmlFor="profile-skills" className={labelClass}>
            Skills (comma separated)
          </label>
          <input
            id="profile-skills"
            value={skillsText}
            onChange={(event) => setSkillsText(event.target.value)}
            placeholder="TypeScript, Python, product design"
            className={`${inputClass} mt-1`}
          />
        </div>
      </section>

      <section aria-labelledby="experience-heading" className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between">
          <h2 id="experience-heading" className="text-lg font-semibold">
            Experience
          </h2>
          <button
            type="button"
            onClick={() =>
              setExperience((rows) => [...rows, { title: "", company: "", dates: "", highlights: "" }])
            }
            className={secondaryButton}
          >
            Add role
          </button>
        </div>
        {experience.length === 0 ? (
          <p className="text-sm text-slate-600 dark:text-slate-300">No roles added yet.</p>
        ) : (
          <ol className="space-y-4">
            {experience.map((row, index) => (
              <li key={index} className="space-y-3 rounded-xl border border-slate-200 p-4 dark:border-slate-800">
                <div className="grid gap-3 sm:grid-cols-3">
                  <div>
                    <label className={labelClass} htmlFor={`exp-title-${index}`}>
                      Title
                    </label>
                    <input
                      id={`exp-title-${index}`}
                      value={row.title}
                      onChange={(event) => updateExperience(index, { title: event.target.value })}
                      className={`${inputClass} mt-1`}
                    />
                  </div>
                  <div>
                    <label className={labelClass} htmlFor={`exp-company-${index}`}>
                      Company
                    </label>
                    <input
                      id={`exp-company-${index}`}
                      value={row.company}
                      onChange={(event) => updateExperience(index, { company: event.target.value })}
                      className={`${inputClass} mt-1`}
                    />
                  </div>
                  <div>
                    <label className={labelClass} htmlFor={`exp-dates-${index}`}>
                      Dates
                    </label>
                    <input
                      id={`exp-dates-${index}`}
                      value={row.dates}
                      onChange={(event) => updateExperience(index, { dates: event.target.value })}
                      placeholder="2022 – present"
                      className={`${inputClass} mt-1`}
                    />
                  </div>
                </div>
                <div>
                  <label className={labelClass} htmlFor={`exp-highlights-${index}`}>
                    Highlights (one per line)
                  </label>
                  <textarea
                    id={`exp-highlights-${index}`}
                    rows={3}
                    value={row.highlights}
                    onChange={(event) => updateExperience(index, { highlights: event.target.value })}
                    className={`${inputClass} mt-1`}
                  />
                </div>
                <button
                  type="button"
                  onClick={() => setExperience((rows) => rows.filter((_, i) => i !== index))}
                  className={smallButton}
                >
                  Remove role
                </button>
              </li>
            ))}
          </ol>
        )}
      </section>

      <section aria-labelledby="education-heading" className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between">
          <h2 id="education-heading" className="text-lg font-semibold">
            Education
          </h2>
          <button
            type="button"
            onClick={() => setEducation((rows) => [...rows, { institution: "", degree: "", dates: "" }])}
            className={secondaryButton}
          >
            Add education
          </button>
        </div>
        {education.length === 0 ? (
          <p className="text-sm text-slate-600 dark:text-slate-300">No education added yet.</p>
        ) : (
          <ol className="space-y-4">
            {education.map((row, index) => (
              <li key={index} className="space-y-3 rounded-xl border border-slate-200 p-4 dark:border-slate-800">
                <div className="grid gap-3 sm:grid-cols-3">
                  <div>
                    <label className={labelClass} htmlFor={`edu-institution-${index}`}>
                      Institution
                    </label>
                    <input
                      id={`edu-institution-${index}`}
                      value={row.institution}
                      onChange={(event) => updateEducation(index, { institution: event.target.value })}
                      className={`${inputClass} mt-1`}
                    />
                  </div>
                  <div>
                    <label className={labelClass} htmlFor={`edu-degree-${index}`}>
                      Degree
                    </label>
                    <input
                      id={`edu-degree-${index}`}
                      value={row.degree}
                      onChange={(event) => updateEducation(index, { degree: event.target.value })}
                      className={`${inputClass} mt-1`}
                    />
                  </div>
                  <div>
                    <label className={labelClass} htmlFor={`edu-dates-${index}`}>
                      Dates
                    </label>
                    <input
                      id={`edu-dates-${index}`}
                      value={row.dates}
                      onChange={(event) => updateEducation(index, { dates: event.target.value })}
                      className={`${inputClass} mt-1`}
                    />
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setEducation((rows) => rows.filter((_, i) => i !== index))}
                  className={smallButton}
                >
                  Remove education
                </button>
              </li>
            ))}
          </ol>
        )}
      </section>

      <section aria-labelledby="more-heading" className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <h2 id="more-heading" className="text-lg font-semibold">
          Achievements and links
        </h2>
        <div>
          <label htmlFor="profile-achievements" className={labelClass}>
            Achievements (one per line)
          </label>
          <textarea
            id="profile-achievements"
            rows={3}
            value={achievementsText}
            onChange={(event) => setAchievementsText(event.target.value)}
            className={`${inputClass} mt-1`}
          />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor="profile-linkedin" className={labelClass}>
              LinkedIn URL
            </label>
            <input
              id="profile-linkedin"
              value={linkedinUrl}
              onChange={(event) => setLinkedinUrl(event.target.value)}
              className={`${inputClass} mt-1`}
            />
          </div>
          <div>
            <label htmlFor="profile-portfolio" className={labelClass}>
              Portfolio URL
            </label>
            <input
              id="profile-portfolio"
              value={portfolioUrl}
              onChange={(event) => setPortfolioUrl(event.target.value)}
              className={`${inputClass} mt-1`}
            />
          </div>
        </div>
      </section>

      {saveError ? (
        <p role="alert" className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300">
          {saveError}
        </p>
      ) : null}

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="submit"
          disabled={saving}
          className="inline-flex min-h-11 items-center justify-center rounded-lg bg-brand-600 px-5 text-sm font-medium text-white transition-colors hover:bg-brand-700 disabled:opacity-60"
        >
          {saving ? "Saving…" : "Save profile"}
        </button>
        {savedMessage ? (
          <p role="status" className="text-sm text-slate-600 dark:text-slate-300">
            {savedMessage}
          </p>
        ) : null}
      </div>
    </form>
  );
}
