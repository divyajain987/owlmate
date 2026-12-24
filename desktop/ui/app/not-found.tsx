import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-md px-4 py-24 text-center">
      <p className="text-4xl" aria-hidden>🦉</p>
      <h1 className="mt-4 text-xl font-semibold text-slate-900">That page isn't here</h1>
      <p className="mt-1 text-sm text-slate-600">The link may be old or mistyped.</p>
      <Link href="/" className="mt-6 inline-block rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700">
        Go to OwlMate
      </Link>
    </div>
  );
}
