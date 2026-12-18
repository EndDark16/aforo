import { AppShell } from "@/components/app-shell";
import { RequireRole } from "@/components/require-role";

export default function StaffLayout({ children }: LayoutProps<"/estudio">) {
  return (
    <RequireRole roles={["owner", "coach"]}>
      <AppShell>{children}</AppShell>
    </RequireRole>
  );
}
