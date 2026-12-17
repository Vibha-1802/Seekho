const ITEMS = [
  { id: 'pick', label: 'Coaches', icon: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z' },
  { id: 'detail', label: 'My coach', icon: 'M12 12a4 4 0 100-8 4 4 0 000 8zM4 21a8 8 0 0116 0z' },
  { id: 'chat', label: 'Chat', icon: 'M4 4h16v12H10l-6 5z' },
];

export default function BottomNav({ view, onChange }) {
  return (
    <nav className="bottom-nav" aria-label="Main">
      {ITEMS.map((item) => (
        <button key={item.id} type="button" aria-current={view === item.id ? 'page' : undefined} onClick={() => onChange(item.id)}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d={item.icon} /></svg>
          {item.label}
        </button>
      ))}
    </nav>
  );
}
