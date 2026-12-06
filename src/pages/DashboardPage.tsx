import { ArrowRightOutlined, CheckCircleOutlined, FileTextOutlined, UserAddOutlined, WalletOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Col, Empty, List, Row, Skeleton, Table } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getDashboardSummary } from '../api/dashboard'
import { MetricCards } from '../components/MetricCard'
import { PageHeader } from '../components/PageHeader'
import type { DashboardActivity, DashboardSummary } from '../types/dashboard'
import type { Metric } from '../types/business'

interface SummaryRow { label: string; value: string }

const money = (amount: string) => `₹${Number(amount).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
const metricColors = ['#e0e7ff', '#dcfae6', '#fef3c7', '#f3e8ff']

function activityTitle(action: string): string {
  return action.replace(/[_-]+/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

function activityDetail(activity: DashboardActivity): string {
  const entity = activity.entity_type.replace(/[_-]+/g, ' ')
  const entityId = activity.entity_id ? ` #${activity.entity_id}` : ''
  return `${entity}${entityId} · ${activity.actor_type}`
}

function activityTime(timestamp: string): string {
  const date = new Date(timestamp)
  if (Number.isNaN(date.getTime())) return 'Time unavailable'
  const minutes = Math.max(0, Math.floor((Date.now() - date.getTime()) / 60000))
  if (minutes < 1) return 'Just now'
  if (minutes < 60) return `${minutes} minute${minutes === 1 ? '' : 's'} ago`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} hour${hours === 1 ? '' : 's'} ago`
  return date.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })
}

function activityIcon(entityType: string) {
  if (entityType.toLowerCase().includes('invoice')) return <FileTextOutlined />
  if (entityType.toLowerCase().includes('customer')) return <UserAddOutlined />
  return <CheckCircleOutlined />
}

function createMetrics(summary: DashboardSummary): Metric[] {
  return [
    { label: 'Total invoice amount', value: money(summary.invoices.totalAmount), note: 'Across all invoice statuses', icon: <WalletOutlined />, color: metricColors[0] },
    { label: 'Paid invoice amount', value: money(summary.invoices.paidAmount), note: 'Invoices marked paid', icon: <CheckCircleOutlined />, color: metricColors[1] },
    { label: 'Pending invoice amount', value: money(summary.invoices.pendingAmount), note: 'Invoices marked pending', icon: <FileTextOutlined />, color: metricColors[2] },
    { label: 'Total customers', value: summary.customers.total.toLocaleString('en-IN'), note: 'Customer records', icon: <UserAddOutlined />, color: metricColors[3] },
  ]
}

function createSummaryRows(summary: DashboardSummary): SummaryRow[] {
  return [
    { label: 'Total invoices', value: summary.invoices.total.toLocaleString('en-IN') },
    { label: 'Overdue invoices', value: summary.invoices.overdueCount.toLocaleString('en-IN') },
    { label: 'Total tasks', value: summary.tasks.total.toLocaleString('en-IN') },
    { label: 'Completed tasks', value: summary.tasks.completed.toLocaleString('en-IN') },
    { label: 'Pending tasks', value: summary.tasks.pending.toLocaleString('en-IN') },
  ]
}

export function DashboardPage() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadSummary = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setSummary(await getDashboardSummary())
    } catch (requestError) {
      setSummary(null)
      setError(requestError instanceof Error ? requestError.message : 'Unable to load dashboard summary.')
    } finally { setLoading(false) }
  }, [])

  useEffect(() => { void loadSummary() }, [loadSummary])

  const summaryColumns: ColumnsType<SummaryRow> = [
    { title: 'Measure', dataIndex: 'label', key: 'label' },
    { title: 'Current total', dataIndex: 'value', key: 'value' },
  ]

  return <>
    <PageHeader title="Good morning, Abdul" description="Here is a real-time summary of your business." dataLabel={null} action={<Button type="primary" disabled title="Invoice creation is available on the Invoices page">Create invoice</Button>} />
    {error && <Alert type="error" showIcon message="Dashboard summary could not be loaded" description={error} action={<Button size="small" onClick={() => void loadSummary()}>Retry</Button>} style={{ marginBottom: 18 }} />}
    {loading && <Card className="section-card"><Skeleton active paragraph={{ rows: 4 }} /></Card>}
    {!loading && summary && <>
      <MetricCards items={createMetrics(summary)} />
      <Row gutter={[18, 18]} style={{ marginTop: 18 }}>
        <Col xs={24} xl={15}>
          <Card className="section-card" title="Revenue overview" extra={<span className="demo-badge">DEMO · DECEMBER 2026</span>}>
            <div className="chart-bars" role="img" aria-label="Demo revenue chart for December 2026">
              {[48, 65, 43, 78, 60, 88, 72, 96].map((height, index) => <div className="chart-column" key={index}><div style={{ height: `${height}%` }} /><span>{['4', '7', '10', '13', '16', '19', '22', '25'][index]}</span></div>)}
            </div>
          </Card>
        </Col>
        <Col xs={24} xl={9}>
          <Card className="section-card" title="Business activity" extra={<span>{summary.recentActivities.length} recent</span>}>
            <List
              locale={{ emptyText: <Empty description="No recent activity found." /> }}
              dataSource={summary.recentActivities}
              renderItem={(activity) => <List.Item className="activity-item">
                <List.Item.Meta
                  avatar={<div className="activity-icon" aria-hidden="true">{activityIcon(activity.entity_type)}</div>}
                  title={<div className="activity-title">{activityTitle(activity.action)}</div>}
                  description={<><div className="activity-detail">{activityDetail(activity)}</div><div className="activity-detail">{activityTime(activity.created_at)}</div></>}
                />
              </List.Item>}
            />
          </Card>
        </Col>
        <Col span={24}>
          <Card className="section-card" title="Operational summary" extra={<Link to="/tasks">View tasks <ArrowRightOutlined aria-hidden="true" /></Link>}>
            <Table<SummaryRow>
              aria-label="Operational summary"
              locale={{ emptyText: <Empty description="No summary data available." /> }}
              pagination={false}
              rowKey="label"
              dataSource={createSummaryRows(summary)}
              columns={summaryColumns}
            />
          </Card>
        </Col>
      </Row>
    </>}
    {!loading && !summary && !error && <Card className="section-card"><Empty description="Dashboard summary is unavailable." /></Card>}
  </>
}
