import { CalendarDays, Camera, CarFront, FileText, FolderOpen, GitPullRequest, Mail, MessagesSquare, NotebookText, Pizza, Plane, Plug, Sheet, UtensilsCrossed, type LucideIcon } from "lucide-react";

// Our own plain marks, so no practice app can be taken for the real company's.
const ICONS: Record<string, [LucideIcon, string]> = {
  calendar: [CalendarDays, "#7E9BD8"], gmail: [Mail, "#C98A86"], drive: [FolderOpen, "#8DAE8F"], docs: [FileText, "#7E9BD8"], sheets: [Sheet, "#7FB296"],
  notion: [NotebookText, "#B8B4AC"], slack: [MessagesSquare, "#B08AB8"], github: [GitPullRequest, "#A6ABB8"], instagram: [Camera, "#C48AA4"],
  swiggy: [UtensilsCrossed, "#CF9A6C"], zomato: [Pizza, "#CB8580"], makemytrip: [Plane, "#7FA8C9"], uber: [CarFront, "#A6ABB8"],
};

export function AppTile({ app }: { app: string }) {
  const [Icon, tone] = ICONS[app] ?? [Plug, "#A6ABB8"];
  return <span className="app-tile" aria-hidden="true" style={{ "--tone": tone } as React.CSSProperties}><Icon /></span>;
}
