import Link from "next/link";

export function RetrieveLogo({ className = "" }: { className?: string }) {
  return (
    <Link className={`retrieve-logo ${className}`} href="/" aria-label="Retrieve home">
      <svg className="retrieve-logo-art" viewBox="0 0 390 100" aria-hidden="true">
        <g transform="translate(4 5)">
          <path d="M43 6a39 39 0 0 0-28 66l12-14A22 22 0 1 1 62 43l14-11A39 39 0 0 0 43 6Z" fill="#052b3b"/>
          <path d="M70 35a28 28 0 0 1-14 48H33l12-11-11-12-27 23 27 24 11-12-6-6h18a47 47 0 0 0 23-87Z" fill="#14a8a6" transform="translate(0 -14) scale(.96)"/>
          <rect x="31" y="34" width="22" height="22" rx="4" fill="#052b3b"/>
        </g>
        <text x="112" y="62" fill="#052b3b" fontFamily="Arial, Helvetica, sans-serif" fontSize="55" fontWeight="750" letterSpacing="-2">Retrieve</text>
        <text x="135" y="83" fill="#052b3b" fontFamily="Arial, Helvetica, sans-serif" fontSize="12" fontWeight="600" letterSpacing="6">LOST &amp; FOUND</text>
      </svg>
    </Link>
  );
}
