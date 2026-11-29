import Link from "next/link";

export function BennettLockup({ className = "" }: { className?: string }) {
  return (
    <Link className={`bennett-lockup ${className}`} href="/" aria-label="Bennett University, Retrieve campus archive home">
      <svg className="bennett-crest" viewBox="0 0 54 64" aria-hidden="true">
        <path d="M27 2 50 9v22c0 15-9 24-23 31C13 55 4 46 4 31V9z" fill="#8f1f28" stroke="#6d1920" strokeWidth="2" />
        <path d="M27 8 44 13v18c0 11-6 18-17 24C16 49 10 42 10 31V13z" fill="#a72a31" stroke="#f5d8c3" strokeWidth="1.5" />
        <path d="M14 36q13-8 26 0v8q-13 9-26 0z" fill="#e9d6b5" />
        <path d="M17 17h8v13h-8zm12 0h8v13h-8z" fill="#f4e7d0" />
        <text x="27" y="42" textAnchor="middle" fill="#6d1920" fontSize="13" fontFamily="Georgia" fontWeight="bold">B</text>
      </svg>
      <span className="bennett-wordmark"><strong>BENNETT</strong><strong>UNIVERSITY</strong><small>THE TIMES GROUP</small><em>RETRIEVE · CAMPUS LOST &amp; FOUND</em></span>
    </Link>
  );
}
