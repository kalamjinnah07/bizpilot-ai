import { ArrowUpOutlined } from '@ant-design/icons'
import { Card, Col, Row } from 'antd'
import type { Metric } from '../types/business'
export function MetricCards({ items }: { items: Metric[] }) { return <Row gutter={[18, 18]}>{items.map((item) => <Col xs={24} sm={12} xl={6} key={item.label}><Card className="metric-card" styles={{ body: { padding: 20 } }}><div style={{ display: 'flex', justifyContent: 'space-between' }}><div><div className="metric-label">{item.label}</div><div className="metric-value">{item.value}</div></div><div className="metric-icon" style={{ background: item.color }}>{item.icon}</div></div><div className={`metric-footer ${item.positive ? 'positive' : ''}`}>{item.positive && <ArrowUpOutlined />} {item.note}</div></Card></Col>)}</Row> }
