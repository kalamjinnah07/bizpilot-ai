export interface DashboardActivity {
  id: number
  actor_type: string
  action: string
  entity_type: string
  entity_id: string | null
  created_at: Date
}

export interface DashboardSummary {
  customers: {
    total: number
  }
  invoices: {
    total: number
    totalAmount: string
    paidAmount: string
    pendingAmount: string
    overdueCount: number
  }
  tasks: {
    total: number
    completed: number
    pending: number
  }
  recentActivities: DashboardActivity[]
}
