"use client";

import { useRouter } from "next/navigation";

import { UpcomingClasses } from "@/components/staff/upcoming-classes";
import { PageHeader } from "@/components/states";
import { WeekCalendar } from "@/components/week-calendar";

export default function StaffClassesPage() {
  const router = useRouter();
  return (
    <>
      <PageHeader
        title="Clases"
        description="Abre una clase para ver la lista, tomar asistencia o cancelarla."
      />
      <UpcomingClasses />
      <WeekCalendar
        staff
        onSelect={(s) => router.push(`/estudio/clases/${s.id}`)}
      />
    </>
  );
}
