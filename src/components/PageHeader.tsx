import type { ReactNode } from 'react'
import { Tag } from 'antd'
export function PageHeader({ title, description, action }: { title: string; description: string; action?: ReactNode }) { return <div className="page-header"><div><h1>{title}</h1><p>{description} <Tag bordered={false} color="default" className="demo-badge" aria-label="This page contains demonstration data">DEMO DATA</Tag></p></div>{action}</div> }
