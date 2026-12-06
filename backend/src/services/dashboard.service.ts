import * as dashboardRepository from '../repositories/dashboard.repository.js'
import type { DashboardSummary } from '../types/dashboard.js'

export async function getDashboardSummary(): Promise<DashboardSummary> {
  const result = await dashboardRepository.getDashboardAggregates()
  const invoices = result.invoices
  const tasks = result.tasks
  return {
    customers: { total: result.customers },
    invoices: {
      total: invoices?.total ?? 0,
      totalAmount: invoices?.total_amount ?? '0.00',
      paidAmount: invoices?.paid_amount ?? '0.00',
      pendingAmount: invoices?.pending_amount ?? '0.00',
      overdueCount: invoices?.overdue_count ?? 0,
    },
    tasks: {
      total: tasks?.total ?? 0,
      completed: tasks?.completed ?? 0,
      pending: tasks?.pending ?? 0,
    },
    recentActivities: result.recentActivities,
  }
}
