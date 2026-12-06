import type { ReactNode } from 'react'
import { Tag } from 'antd'
export function PageHeader({ title, description, action, dataLabel = 'DEMO DATA' }: { title: string; description: string; action?: ReactNode; dataLabel?: string | null }) { return <div className="page-header"><div><h1>{title}</h1><p>{description} {dataLabel && <Tag bordered={false} color="default" className="demo-badge" aria-label={`This page contains ${dataLabel.toLowerCase()}`}>{dataLabel}</Tag>}</p></div>{action}</div> }
