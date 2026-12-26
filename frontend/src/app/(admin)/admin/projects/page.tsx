import { fetchAdminProjects } from "@/features/admin/api/queries";
import { ProjectsManager } from "@/features/admin/components/ProjectsManager";

/**
 * Раздел админки «Проекты».
 *
 * Список приезжает на сервере и уходит в клиентский компонент готовым:
 * форма правки живёт в браузере, а первый показ не ждёт ни одного запроса
 * из него.
 */
export default async function AdminProjectsPage() {
  const projects = await fetchAdminProjects();
  return <ProjectsManager projects={projects} />;
}
