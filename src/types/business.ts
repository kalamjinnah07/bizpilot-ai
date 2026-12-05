import type { ReactNode } from 'react'
export type InvoiceStatus = 'Paid' | 'Pending' | 'Overdue'
export interface Invoice { id: string; customer: string; amount: number; dueDate: string; status: InvoiceStatus }
export interface Customer { name: string; email: string; company: string; totalSpend: number; status: 'Active' | 'New' }
export interface Metric { label: string; value: string; note: string; positive?: boolean; icon: ReactNode; color: string }
export interface Activity { title: string; detail: string; time: string; icon: ReactNode }
