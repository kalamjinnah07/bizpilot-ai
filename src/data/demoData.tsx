import { CheckCircleOutlined, FileTextOutlined, UserAddOutlined, WalletOutlined } from '@ant-design/icons'
import type { Activity, Customer, Invoice, Metric } from '../types/business'
export const invoices: Invoice[] = [
  { id: 'INV-2048', customer: 'Nova Labs Pvt. Ltd.', amount: 128000, dueDate: 'Dec 12, 2026', status: 'Pending' },
  { id: 'INV-2047', customer: 'Aster & Co.', amount: 76400, dueDate: 'Dec 08, 2026', status: 'Paid' },
  { id: 'INV-2046', customer: 'Pixelcraft Studio', amount: 45800, dueDate: 'Dec 04, 2026', status: 'Overdue' },
  { id: 'INV-2045', customer: 'Kite Logistics', amount: 91200, dueDate: 'Dec 18, 2026', status: 'Pending' },
]
export const customers: Customer[] = [
  { name: 'Ananya Mehta', email: 'ananya@novalabs.in', company: 'Nova Labs Pvt. Ltd.', totalSpend: 462000, status: 'Active' },
  { name: 'Rohan Shah', email: 'rohan@asterco.in', company: 'Aster & Co.', totalSpend: 286500, status: 'Active' },
  { name: 'Maya Singh', email: 'maya@pixelcraft.io', company: 'Pixelcraft Studio', totalSpend: 184200, status: 'New' },
]
export const metrics: Metric[] = [
  { label: 'Total revenue', value: '₹12.84L', note: '12.5% vs. last month', positive: true, icon: <WalletOutlined />, color: '#e0e7ff' },
  { label: 'Pending invoices', value: '₹2.19L', note: '8 invoices awaiting payment', icon: <FileTextOutlined />, color: '#fef3c7' },
  { label: 'Total customers', value: '248', note: '18 new this month', positive: true, icon: <UserAddOutlined />, color: '#dcfae6' },
  { label: 'Automations run', value: '1,482', note: '98.7% completed successfully', positive: true, icon: <CheckCircleOutlined />, color: '#f3e8ff' },
]
export const activities: Activity[] = [
  { title: 'Invoice INV-2047 was paid', detail: 'Aster & Co. completed a payment of ₹76,400.', time: '18 minutes ago', icon: <CheckCircleOutlined /> },
  { title: 'New customer added', detail: 'Maya Singh from Pixelcraft Studio joined your workspace.', time: '2 hours ago', icon: <UserAddOutlined /> },
  { title: 'Payment reminder scheduled', detail: 'A reminder will be sent for INV-2048 tomorrow.', time: '4 hours ago', icon: <FileTextOutlined /> },
]
