import { AppShell } from "@/components/app-shell";
import { RequireRole } from "@/components/require-role";

export default function ClientLayout({ children }: LayoutProps<"/">) {
  return (
    <RequireRole roles={["client"]}>
      <AppShell>{children}</AppShell>
    </RequireRole>
  );
}
