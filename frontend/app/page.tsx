import Link from "next/link";
import { BookOpen, Camera, GraduationCap, ListChecks } from "lucide-react";

const modules = [
  {
    icon: GraduationCap,
    title: "Student records",
    text: "Maintain student profiles and register face samples through a webcam.",
  },
  {
    icon: BookOpen,
    title: "Subjects and enrollment",
    text: "Manage courses independently from academic departments.",
  },
  {
    icon: Camera,
    title: "Attendance sessions",
    text: "Recognize enrolled students and record attendance for the selected subject.",
  },
];

const workflow = [
  "Sign in and select a subject.",
  "Start a session and recognize enrolled students by webcam.",
  "Review recognized students and finalize the session.",
  "View saved Present and Absent records for that subject.",
];

export default function HomePage() {
  return (
    <main className="min-h-screen bg-slate-50 text-slate-900">
      <nav className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <Link href="/" className="flex items-center gap-3">
            <span className="flex h-11 w-11 items-center justify-center rounded-lg bg-emerald-800 text-lg font-bold text-white">
              DIU
            </span>
            <span>
              <span className="block font-semibold text-slate-900">Daffodil International University</span>
              <span className="block text-sm text-slate-600">Smart Attendance Management System</span>
            </span>
          </Link>
          <div className="flex items-center gap-3">
            <Link href="/signin" className="rounded-md px-4 py-2 font-medium text-emerald-900 hover:bg-emerald-50">
              Teacher sign in
            </Link>
            <Link href="/signup" className="rounded-md bg-emerald-800 px-4 py-2 font-semibold text-white hover:bg-emerald-900">
              Create account
            </Link>
          </div>
        </div>
      </nav>

      <section className="border-b border-emerald-950 bg-emerald-900 text-white">
        <div className="mx-auto grid max-w-7xl gap-10 px-4 py-16 sm:px-6 md:grid-cols-[1.4fr_0.6fr] md:items-center md:py-24">
          <div>
            <p className="mb-4 text-sm font-semibold uppercase tracking-[0.16em] text-emerald-200">
              University attendance project
            </p>
            <h1 className="max-w-3xl text-3xl font-bold leading-tight sm:text-5xl">
              DIU Smart Attendance Management System
            </h1>
            <p className="mt-5 max-w-2xl text-lg leading-8 text-emerald-50">
              Manage student records, subject enrollment, and teacher-led attendance sessions in one academic workspace.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/signin" className="rounded-md bg-white px-5 py-3 font-semibold text-emerald-900 hover:bg-emerald-50">
                Sign in to continue
              </Link>
              <Link href="#workflow" className="rounded-md border border-emerald-200 px-5 py-3 font-semibold text-white hover:bg-emerald-800">
                View workflow
              </Link>
            </div>
          </div>
          <div className="rounded-xl border border-emerald-700 bg-emerald-950/40 p-6">
            <p className="text-sm font-semibold uppercase tracking-wide text-emerald-200">Academic setup</p>
            <ul className="mt-4 space-y-3 text-sm text-emerald-50">
              <li>Configurable student profiles</li>
              <li>Active academic subjects and enrollments</li>
              <li>Subject-specific class attendance</li>
              <li>Teacher-controlled session finalization</li>
            </ul>
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6">
        <div className="mb-8 max-w-2xl">
          <p className="text-sm font-semibold uppercase tracking-wide text-emerald-800">System modules</p>
          <h2 className="mt-2 text-2xl font-bold sm:text-3xl">Tools for classroom attendance</h2>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          {modules.map(({ icon: Icon, title, text }) => (
            <article key={title} className="rounded-lg border border-slate-200 bg-white p-6">
              <Icon className="h-6 w-6 text-emerald-800" aria-hidden="true" />
              <h3 className="mt-4 font-semibold">{title}</h3>
              <p className="mt-2 text-sm leading-6 text-slate-600">{text}</p>
            </article>
          ))}
        </div>
      </section>

      <section id="workflow" className="border-y border-slate-200 bg-white">
        <div className="mx-auto grid max-w-7xl gap-10 px-4 py-14 sm:px-6 md:grid-cols-2">
          <div>
            <p className="text-sm font-semibold uppercase tracking-wide text-emerald-800">Teacher workflow</p>
            <h2 className="mt-2 text-2xl font-bold">A clear attendance process</h2>
            <ol className="mt-6 space-y-4">
              {workflow.map((step, index) => (
                <li key={step} className="flex gap-3 text-slate-700">
                  <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-sm font-bold text-emerald-900">
                    {index + 1}
                  </span>
                  <span className="pt-0.5">{step}</span>
                </li>
              ))}
            </ol>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-6">
            <div className="flex items-center gap-2 text-emerald-900">
              <ListChecks className="h-5 w-5" aria-hidden="true" />
              <h3 className="font-semibold">Initial subjects</h3>
            </div>
            <ul className="mt-4 divide-y divide-slate-200">
              <li className="py-3 text-sm text-slate-700">Machine Learning and Artificial Neural Network</li>
              <li className="py-3 text-sm text-slate-700">Engineering Economics</li>
            </ul>
            <p className="mt-4 border-l-4 border-rose-700 pl-3 text-sm leading-6 text-slate-600">
              Attendance records are a classroom aid. Teachers should review records and consider other evidence for consequential decisions.
            </p>
          </div>
        </div>
      </section>

      <footer className="border-t border-slate-200 bg-slate-100">
        <div className="mx-auto flex max-w-7xl flex-col gap-1 px-4 py-6 text-sm text-slate-600 sm:px-6">
          <p className="font-semibold text-slate-800">DIU Smart Attendance Management System</p>
          <p>Daffodil International University · University project</p>
        </div>
      </footer>
    </main>
  );
}
