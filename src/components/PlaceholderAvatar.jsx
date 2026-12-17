const INK = '#2B2350';
const SKIN = '#D99A6C';
const line = { fill: 'none', stroke: INK, strokeWidth: 3.5, strokeLinecap: 'round' };

const FACES = {
  happy: (
    <>
      <circle cx="38" cy="52" r="4.5" /><circle cx="62" cy="52" r="4.5" />
      <path d="M39 67q11 10 22 0" {...line} />
    </>
  ),
  thinking: (
    <>
      <circle cx="40" cy="49" r="4.5" /><circle cx="64" cy="49" r="4.5" />
      <path d="M57 39q7-5 14-1" {...line} />
      <path d="M43 70q7-3 14 0" {...line} />
    </>
  ),
  cheering: (
    <>
      <path d="M32 54q6-9 12 0M56 54q6-9 12 0" {...line} />
      <path d="M37 64h26q-2 15-13 15T37 64z" />
      <path d="M43 75q7-5 14 0-7 6-14 0z" fill="#F0708A" />
    </>
  ),
  encouraging: (
    <>
      <circle cx="38" cy="52" r="4.5" />
      <path d="M56 52q6-6 12 0" {...line} />
      <path d="M38 66q12 13 24 0" {...line} />
      <circle cx="29" cy="63" r="5" fill="#F0708A" opacity=".55" />
      <circle cx="71" cy="63" r="5" fill="#F0708A" opacity=".55" />
    </>
  ),
};

const head = <circle cx="50" cy="54" r="32" fill={SKIN} />;

const HEADS = {
  bun: (
    <>
      <circle cx="50" cy="14" r="11" fill={INK} />
      <circle cx="50" cy="51" r="36" fill={INK} />
      {head}
      <path d="M18 52q2-32 32-32t32 32q-20-4-32-22-9 18-32 22z" fill={INK} />
      <circle cx="50" cy="34" r="2.5" fill="#C92A5C" />
    </>
  ),
  short: (
    <>
      {head}
      <path d="M18 50q-3-34 34-33 33 1 30 33-6-16-14-19-20 8-44 5-5 5-6 14z" fill={INK} />
    </>
  ),
  pigtails: (
    <>
      <circle cx="16" cy="62" r="13" fill="#4A2C24" /><circle cx="84" cy="62" r="13" fill="#4A2C24" />
      {head}
      <path d="M17 54q0-36 33-36t33 36q-14-2-22-18-16 16-44 18z" fill="#4A2C24" />
      <circle cx="19" cy="49" r="4" fill="#C92A5C" /><circle cx="81" cy="49" r="4" fill="#C92A5C" />
    </>
  ),
  cap: (
    <>
      {head}
      <path d="M19 44q2-28 31-28t31 28z" fill="#3D6FD1" />
      <path d="M19 40h62q10 1 12 7H19z" fill="#2B55AA" />
    </>
  ),
  cat: (
    <>
      <path d="M18 46L20 10l26 16zM82 46L80 10 54 26z" fill="#F4F1F8" stroke={INK} strokeWidth="2.5" strokeLinejoin="round" />
      <circle cx="50" cy="56" r="34" fill="#F4F1F8" stroke={INK} strokeWidth="2.5" />
      <path d="M46 60h8l-4 4z" fill="#F0708A" />
      <path d="M6 58l18 3M7 70l18-4M94 58l-18 3M93 70l-18-4" {...line} strokeWidth="2" />
    </>
  ),
  dog: (
    <>
      <circle cx="50" cy="54" r="33" fill="#E7B678" />
      <ellipse cx="17" cy="47" rx="12" ry="25" fill="#8A5433" transform="rotate(18 17 47)" />
      <ellipse cx="83" cy="47" rx="12" ry="25" fill="#8A5433" transform="rotate(-18 83 47)" />
      <ellipse cx="50" cy="69" rx="20" ry="16" fill="#FBE5C8" />
      <ellipse cx="50" cy="59" rx="7" ry="4.5" fill={INK} />
    </>
  ),
};

export default function PlaceholderAvatar({ character, expression, label, className }) {
  return (
    <svg className={`avatar ${className}`} viewBox="0 0 100 100" role="img" aria-label={label}>
      <circle cx="50" cy="50" r="50" fill={character.color} />
      {HEADS[character.art] ?? head}
      <g fill={INK}>{FACES[expression] ?? FACES.happy}</g>
    </svg>
  );
}
