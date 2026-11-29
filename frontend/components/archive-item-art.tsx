
import Image from "next/image";
export type ArchiveArtKind = "headphones" | "id" | "wallet" | "notebook" | "bottle" | "backpack";

const itemLabels: Record<ArchiveArtKind, string> = {
  headphones: "black wireless headphones",
  id: "blue university ID card",
  wallet: "brown leather wallet",
  notebook: "mathematics notebook",
  bottle: "silver water bottle",
  backpack: "black backpack",
};

const itemPhotos: Record<ArchiveArtKind, string> = {
  headphones: "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=900&q=85",
  id: "https://images.unsplash.com/photo-1563013544-824ae1b704d3?auto=format&fit=crop&w=900&q=85",
  wallet: "https://images.unsplash.com/photo-1627123424574-724758594e93?auto=format&fit=crop&w=900&q=85",
  notebook: "https://images.unsplash.com/photo-1531346878377-a5be20888e57?auto=format&fit=crop&w=900&q=85",
  bottle: "https://images.unsplash.com/photo-1602143407151-7111542de6e8?auto=format&fit=crop&w=900&q=85",
  backpack: "https://images.unsplash.com/photo-1553062407-98eeb64c6a62?auto=format&fit=crop&w=900&q=85",
};

export function ArchiveItemArt({ kind, className = "" }: { kind: ArchiveArtKind; className?: string }) {
  return (
    <div className={`archive-art archive-art-${kind} ${className}`} role="img" aria-label={`Sample photo of ${itemLabels[kind]}`}>
      <Image fill sizes="(max-width: 680px) 50vw, 360px" className="archive-art-photo" src={itemPhotos[kind]} alt="" aria-hidden="true" loading="lazy" referrerPolicy="no-referrer" onError={(event) => { event.currentTarget.hidden = true; }} />
      <svg viewBox="0 0 420 270" aria-hidden="true">
        <defs>
          <linearGradient id={`paper-${kind}`} x1="0" x2="1" y1="0" y2="1"><stop stopColor="#efe1ce" /><stop offset="1" stopColor="#d5bea1" /></linearGradient>
          <linearGradient id={`object-${kind}`} x1="0" x2="1" y1="0" y2="1"><stop stopColor="#77604b" /><stop offset="1" stopColor="#352820" /></linearGradient>
          <filter id={`shadow-${kind}`} x="-30%" y="-30%" width="160%" height="170%"><feDropShadow dx="0" dy="9" stdDeviation="7" floodColor="#352820" floodOpacity=".18" /></filter>
        </defs>
        <rect width="420" height="270" fill={`url(#paper-${kind})`} />
        <path d="M0 219q94-24 186-5t234 3v53H0z" fill="#b79b7c" opacity=".36" />
        <path d="M22 23h72M327 32h70M33 238h65" stroke="#9b8064" strokeOpacity=".38" strokeDasharray="3 6" />
        <g filter={`url(#shadow-${kind})`}>
          {kind === "headphones" && <><path d="M137 143v-25a73 73 0 0 1 146 0v25" fill="none" stroke="#292a27" strokeWidth="20" strokeLinecap="round"/><rect x="126" y="132" width="47" height="82" rx="17" fill="#292a27"/><rect x="247" y="132" width="47" height="82" rx="17" fill="#292a27"/><rect x="136" y="145" width="11" height="55" rx="5" fill="#716a60"/><rect x="271" y="145" width="11" height="55" rx="5" fill="#716a60"/></>}
          {kind === "id" && <><g transform="rotate(-8 211 144)"><rect x="114" y="65" width="190" height="141" rx="6" fill="#f8f1e4" stroke="#765f49" strokeWidth="3"/><rect x="114" y="65" width="190" height="42" fill="#526c79"/><circle cx="155" cy="144" r="26" fill="#b8a48a"/><path d="M137 176q18-26 37 0" fill="#9a785d"/><path d="M195 130h81m-81 20h66m-66 20h76" stroke="#93816f" strokeWidth="6" strokeLinecap="round"/><text x="134" y="93" fill="#f8f1e4" fontSize="15" fontFamily="Georgia">BENNETT</text></g></>}
          {kind === "wallet" && <><g transform="rotate(5 210 144)"><rect x="121" y="78" width="180" height="127" rx="15" fill="#754b31" stroke="#543522" strokeWidth="4"/><path d="M132 100h157v27H132z" fill="#8c603d"/><path d="M131 121h159v71H131z" fill={`url(#object-${kind})`}/><rect x="235" y="139" width="71" height="44" rx="13" fill="#b48a52" stroke="#63462e" strokeWidth="3"/><circle cx="257" cy="161" r="7" fill="#6c5035"/><path d="M141 93h141" stroke="#c39d70" strokeWidth="2" strokeDasharray="3 4"/></g></>}
          {kind === "notebook" && <><g transform="rotate(-7 210 144)"><rect x="128" y="54" width="165" height="173" rx="5" fill="#9d5d48" stroke="#6b4033" strokeWidth="4"/><rect x="142" y="64" width="151" height="163" rx="3" fill="#fbf4e8"/><path d="M164 92h104m-104 20h104m-104 20h91m-91 20h104m-104 20h95m-95 20h104" stroke="#8e9a9a" strokeWidth="2"/><path d="m167 112 14 10 18-22m-31 62 14 10 18-22" fill="none" stroke="#8a5341" strokeWidth="4"/><path d="M133 57v166" stroke="#6b4033" strokeWidth="8"/></g></>}
          {kind === "bottle" && <><path d="M182 58h56v26l18 22v91q0 22-22 22h-48q-22 0-22-22v-91l18-22z" fill="#c8d0c9" stroke="#62706a" strokeWidth="4"/><path d="M183 57h54v23h-54z" fill="#eee4d3" stroke="#62706a" strokeWidth="4"/><path d="M169 148h87v41q0 22-22 22h-43q-22 0-22-22z" fill="#9ba9a1" opacity=".6"/><path d="M185 112h49" stroke="#faf7ee" strokeWidth="7" strokeLinecap="round" opacity=".8"/></>}
          {kind === "backpack" && <><path d="M163 103q1-35 47-35t47 35l25 21 12 85q-2 13-16 13H134q-15 0-16-13l13-85z" fill="#373b38" stroke="#252825" strokeWidth="4"/><path d="M161 113q-20 15-18 47m116-47q20 15 18 47" fill="none" stroke="#746c60" strokeWidth="8" strokeLinecap="round"/><path d="M158 148q50-22 100 0l7 48q-57 23-114 0z" fill="#55594f" stroke="#292d29" strokeWidth="4"/><path d="M182 167q27-10 54 0v27q-27 10-54 0z" fill="#8f765b"/><path d="M193 175h32" stroke="#d5c19f" strokeWidth="3" strokeLinecap="round"/></>}
        </g>
        <circle cx="372" cy="213" r="24" fill="#f6ecdd" stroke="#8e745a" strokeDasharray="3 4"/><text x="372" y="218" textAnchor="middle" fill="#715943" fontSize="12" fontFamily="monospace">F/L</text>
      </svg>
      <span className="art-caption">ARCHIVE PLATE · BENNETT UNIVERSITY</span>
    </div>
  );
}
