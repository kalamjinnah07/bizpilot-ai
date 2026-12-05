import { Tag } from 'antd'
import type { InvoiceStatus } from '../types/business'
const colors: Record<InvoiceStatus, string> = { Paid: 'success', Pending: 'warning', Overdue: 'error' }
export function StatusTag({ status }: { status: InvoiceStatus }) { return <Tag color={colors[status]}>{status}</Tag> }
