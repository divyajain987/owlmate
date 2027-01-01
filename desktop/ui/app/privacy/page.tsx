import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Privacy and terms · OwlMate" };

const UPDATED = "1 January 2027";

const SECTIONS: { title: string; body: (string | string[])[] }[] = [
  {
    title: "What OwlMate is",
    body: [
      "OwlMate is a practice app for school exams. Parents make an account and add their children; children practise questions, see their progress, and earn stars. It is being tested with a small number of families, so some things will change. If this page changes in an important way, you will be asked to read it again.",
      "OwlMate is run by one person, \"the app owner\": the person who gave you access. They look after the computer or server it runs on.",
    ],
  },
  {
    title: "What OwlMate keeps",
    body: [
      ["A parent: name, email, a password (kept only in scrambled form, so no one can read it), and a phone number only if you add one for WhatsApp reminders.",
       "A child: first name, class, school and board, and a login name and password (kept in scrambled form).",
       "What a child does: the questions answered, written answers, marks, the days practised, stars and treats, and the practice tests made for them.",
       "What a parent adds: exam dates, holidays and other calendar entries, and the papers and photos added to the content library, together with the agreement you accepted when you added them.",
       "What you send us: feedback, and reports about a question. The page you were on and your browser type are added to feedback to help find a problem."],
      "OwlMate does not use advertising, does not track you across other websites, does not ask for a location, and does not sell or give your information to anyone.",
    ],
  },
  {
    title: "Who can see it",
    body: [
      ["A child sees their own practice and progress.",
       "A parent sees their own children's progress, answers and tests, and what they added to the library. A parent cannot see another family.",
       "The app owner can see accounts, what was added to the library, reports and feedback, and can open the whole database when making or restoring a backup. The owner is the only other person who can."],
    ],
  },
  {
    title: "Sign-in, email, WhatsApp and the AI service",
    body: [
      "OwlMate uses one cookie, to keep you signed in. It lasts up to 12 hours. Parents and the owner are signed out after 20 minutes of not using it.",
      "Sign-in codes and reminders (for example, an exam coming up) are sent by email. If a parent adds a phone number and turns it on, they can also come by WhatsApp. A reminder names the child by first name and the exam.",
      "An uploaded paper is read by an AI service (Anthropic's Claude) only if the app owner chooses to read it and you agreed to that when adding it. The pages are sent to that service to be read. Nothing else about you or your child is sent.",
    ],
  },
  {
    title: "The content library",
    body: [
      "Parents can add previous-year papers, worksheets and notes. With your agreement, OwlMate may use them to make new practice questions for its question bank, which every child who uses OwlMate may then practise, and to learn how questions are worded and marked. The questions are new ones, not copies, and the owner checks every question before a child sees it. Your original files stay with the owner.",
      "You can stop adding at any time. What you have already added, and the questions made from it, stay in OwlMate, and after you stop you cannot take them back. Please add only papers that are your own child's, or that the school or board allows sharing, and cover any child's name and marks.",
    ],
  },
  {
    title: "Children",
    body: [
      "A parent makes a child's account, and a child should use OwlMate with a parent's knowledge. OwlMate asks a child for a first name and nothing more, and it is not meant for children to talk to strangers: there is no chat and no way for children to see each other. Please ask children not to write personal details, passwords, or other children's names in answers or feedback.",
    ],
  },
  {
    title: "Keeping and removing your information",
    body: [
      "A parent can remove a child from OwlMate in My family, which deletes that child's practice and progress. To remove your whole account, your feedback, or anything you added, ask the app owner; this cannot yet be done on your own, and the owner will do it for you. Copies in a backup are replaced as new backups are made. Things you added to the content library, and the questions made from them, stay as described above.",
    ],
  },
  {
    title: "Rules of use",
    body: [
      ["Use OwlMate for your own child's learning, and keep your password to yourself.",
       "Do not add anything that belongs to someone else, shows another person's private details, or you are not allowed to share.",
       "Questions and answers written by or with the help of software can be wrong. If something looks wrong, use the Incorrect button or send feedback, so it can be fixed. OwlMate is a way to practise, not a replacement for school or a teacher.",
       "While OwlMate is being tested it is given as it is. It may change, have faults, or be stopped, and the app owner may remove an account or something added to the library that breaks these rules."],
    ],
  },
  {
    title: "Questions, or to ask us to remove something",
    body: ["Send feedback from inside OwlMate, or ask the person who gave you access."],
  },
];

export default function PrivacyPage() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-10">
      <Link href="/login/" className="mb-6 inline-flex items-center gap-2 text-base font-semibold tracking-tight text-slate-900">
        <span aria-hidden className="text-xl">🦉</span> OwlMate
      </Link>
      <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Privacy and terms</h1>
      <p className="mt-1 text-sm text-slate-600">In plain words. Last updated {UPDATED}.</p>
      <div className="mt-6 space-y-7">
        {SECTIONS.map((s) => (
          <section key={s.title} aria-labelledby={`h-${s.title}`}>
            <h2 id={`h-${s.title}`} className="text-lg font-semibold text-slate-900">{s.title}</h2>
            <div className="mt-2 space-y-3 text-sm leading-6 text-slate-800">
              {s.body.map((b, i) => Array.isArray(b)
                ? <ul key={i} className="list-disc space-y-1.5 pl-5">{b.map((li) => <li key={li}>{li}</li>)}</ul>
                : <p key={i}>{b}</p>)}
            </div>
          </section>
        ))}
      </div>
      <p className="mt-10 text-sm"><Link href="/login/" className="text-indigo-700 underline">Back to OwlMate</Link></p>
    </div>
  );
}
