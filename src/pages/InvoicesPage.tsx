import { PlusOutlined } from '@ant-design/icons'
import { Button, Card, Empty, Table } from 'antd'
import { PageHeader } from '../components/PageHeader'
import { StatusTag } from '../components/StatusTag'
import { invoices } from '../data/demoData'
const money = (amount: number) => `₹${amount.toLocaleString('en-IN')}`
export function InvoicesPage() { return <><PageHeader title="Invoices" description="Track invoices and follow up on outstanding payments." action={<Button type="primary" icon={<PlusOutlined />} disabled title="Invoice creation requires a backend connection">Create invoice</Button>} /><Card className="section-card"><Table aria-label="Demo invoices" locale={{ emptyText: <Empty description="No demo invoices available" /> }} rowKey="id" scroll={{ x: 700 }} dataSource={invoices} columns={[{ title: 'Invoice', dataIndex: 'id' }, { title: 'Customer', dataIndex: 'customer' }, { title: 'Amount', dataIndex: 'amount', render: money }, { title: 'Due date', dataIndex: 'dueDate' }, { title: 'Status', dataIndex: 'status', render: (status) => <StatusTag status={status} /> }]} /></Card></> }
