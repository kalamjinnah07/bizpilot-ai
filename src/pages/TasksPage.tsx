import { DeleteOutlined, EditOutlined, PlusOutlined, ReloadOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Empty, Form, Input, message, Modal, Popconfirm, Select, Space, Table, Tag } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { useCallback, useEffect, useState } from 'react'
import { getCustomers } from '../api/customers'
import { createTask, deleteTask, getTasks, updateTask } from '../api/tasks'
import { PageHeader } from '../components/PageHeader'
import type { Customer } from '../types/customer'
import type { Task, TaskFilters, TaskInput, TaskPagination, TaskPriority, TaskStatus } from '../types/task'

interface TaskFormValues {
  title: string
  description?: string
  status: TaskStatus
  priority: TaskPriority
  customer_id?: number | null
  due_date?: string | null
}

const initialPagination: TaskPagination = { page: 1, limit: 20, total: 0, totalPages: 0 }
const statusOptions = [
  { value: 'todo', label: 'To do' },
  { value: 'in_progress', label: 'In progress' },
  { value: 'completed', label: 'Completed' },
  { value: 'cancelled', label: 'Cancelled' },
]
const priorityOptions = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
]
const statusColors: Record<TaskStatus, string> = {
  todo: 'default',
  in_progress: 'processing',
  completed: 'success',
  cancelled: 'warning',
}
const priorityColors: Record<TaskPriority, string> = {
  low: 'default',
  medium: 'gold',
  high: 'error',
}

async function getAllCustomers(): Promise<Customer[]> {
  const firstPage = await getCustomers(1, 100)
  const remainingPages = await Promise.all(
    Array.from({ length: Math.max(0, firstPage.pagination.totalPages - 1) }, (_, index) => getCustomers(index + 2, 100)),
  )
  return [...firstPage.items, ...remainingPages.flatMap((result) => result.items)]
}

export function TasksPage() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [customers, setCustomers] = useState<Customer[]>([])
  const [pagination, setPagination] = useState<TaskPagination>(initialPagination)
  const [filters, setFilters] = useState<TaskFilters>({})
  const [searchText, setSearchText] = useState('')
  const [loading, setLoading] = useState(true)
  const [customersLoading, setCustomersLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [customersError, setCustomersError] = useState<string | null>(null)
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [editingTask, setEditingTask] = useState<Task | null>(null)
  const [form] = Form.useForm<TaskFormValues>()

  const loadTasks = useCallback(async (page = 1, limit = 20, nextFilters: TaskFilters = {}) => {
    setLoading(true)
    setError(null)
    try {
      const result = await getTasks(page, limit, nextFilters)
      setTasks(result.items)
      setPagination(result.pagination)
    } catch (requestError) {
      setTasks([])
      setError(requestError instanceof Error ? requestError.message : 'Unable to load tasks.')
    } finally { setLoading(false) }
  }, [])

  const loadCustomers = useCallback(async () => {
    setCustomersLoading(true)
    setCustomersError(null)
    try {
      setCustomers(await getAllCustomers())
    } catch (requestError) {
      setCustomersError(requestError instanceof Error ? requestError.message : 'Unable to load customers.')
    } finally { setCustomersLoading(false) }
  }, [])

  useEffect(() => { void loadTasks(1, 20, {}) }, [loadTasks])
  useEffect(() => { void loadCustomers() }, [loadCustomers])

  const openCreateModal = () => {
    setEditingTask(null)
    form.resetFields()
    form.setFieldsValue({ status: 'todo', priority: 'medium' })
    setIsModalOpen(true)
  }

  const openEditModal = (task: Task) => {
    setEditingTask(task)
    form.resetFields()
    form.setFieldsValue({
      title: task.title,
      description: task.description ?? '',
      status: task.status,
      priority: task.priority,
      customer_id: task.customer_id ?? undefined,
      due_date: task.due_date ?? '',
    })
    setIsModalOpen(true)
  }

  const closeModal = () => {
    if (!submitting) setIsModalOpen(false)
  }

  const saveTask = async () => {
    try {
      const values = await form.validateFields()
      const input: TaskInput = {
        title: values.title.trim(),
        description: values.description?.trim() || null,
        status: values.status,
        priority: values.priority,
        customer_id: values.customer_id ?? null,
        due_date: values.due_date || null,
      }
      setSubmitting(true)
      if (editingTask) {
        await updateTask(editingTask.id, input)
        message.success('Task updated successfully.')
      } else {
        await createTask(input)
        message.success('Task created successfully.')
      }
      setIsModalOpen(false)
      await loadTasks(editingTask ? pagination.page : 1, pagination.limit, filters)
    } catch (requestError) {
      if (requestError instanceof Error) message.error(requestError.message)
    } finally { setSubmitting(false) }
  }

  const removeTask = async (task: Task) => {
    setDeletingId(task.id)
    try {
      await deleteTask(task.id)
      message.success('Task deleted successfully.')
      const nextPage = tasks.length === 1 && pagination.page > 1 ? pagination.page - 1 : pagination.page
      await loadTasks(nextPage, pagination.limit, filters)
    } catch (requestError) {
      message.error(requestError instanceof Error ? requestError.message : 'Unable to delete task.')
    } finally { setDeletingId(null) }
  }

  const applyFilters = (nextFilters: TaskFilters) => {
    setFilters(nextFilters)
    void loadTasks(1, pagination.limit, nextFilters)
  }

  const columns: ColumnsType<Task> = [
    { title: 'Task', dataIndex: 'title', key: 'title' },
    { title: 'Description', dataIndex: 'description', key: 'description', render: (description: string | null) => description || '—' },
    { title: 'Customer', dataIndex: 'customer_name', key: 'customer_name', render: (name: string | null) => name ?? 'Unassigned' },
    { title: 'Due date', dataIndex: 'due_date', key: 'due_date', render: (date: string | null) => date ?? '—' },
    { title: 'Priority', dataIndex: 'priority', key: 'priority', render: (priority: TaskPriority) => <Tag color={priorityColors[priority]}>{priorityOptions.find((option) => option.value === priority)?.label}</Tag> },
    { title: 'Status', dataIndex: 'status', key: 'status', render: (status: TaskStatus) => <Tag color={statusColors[status]}>{statusOptions.find((option) => option.value === status)?.label}</Tag> },
    {
      title: 'Actions',
      key: 'actions',
      fixed: 'right',
      render: (_, task) => <Space size="small">
        <Button type="link" icon={<EditOutlined />} onClick={() => openEditModal(task)} aria-label={`Edit ${task.title}`}>Edit</Button>
        <Popconfirm title="Delete task?" description="This cannot be undone." okText="Delete" okButtonProps={{ danger: true, loading: deletingId === task.id }} onConfirm={() => void removeTask(task)}>
          <Button type="link" danger icon={<DeleteOutlined />} loading={deletingId === task.id} aria-label={`Delete ${task.title}`}>Delete</Button>
        </Popconfirm>
      </Space>,
    },
  ]

  return <>
    <PageHeader title="Tasks" description="Organize work and keep track of what needs to get done." dataLabel={null} action={<Button type="primary" icon={<PlusOutlined />} onClick={openCreateModal}>Add task</Button>} />
    {error && <Alert type="error" showIcon message="Tasks could not be loaded" description={error} action={<Button size="small" icon={<ReloadOutlined />} onClick={() => void loadTasks(pagination.page, pagination.limit, filters)}>Retry</Button>} style={{ marginBottom: 18 }} />}
    {customersError && <Alert type="error" showIcon message="Customers could not be loaded" description={customersError} action={<Button size="small" icon={<ReloadOutlined />} onClick={() => void loadCustomers()}>Retry</Button>} style={{ marginBottom: 18 }} />}
    <Card className="section-card">
      <Space wrap style={{ marginBottom: 16 }}>
        <Input.Search
          aria-label="Search task title"
          placeholder="Search task title"
          allowClear
          value={searchText}
          onChange={(event) => {
            const value = event.target.value
            setSearchText(value)
            if (!value && filters.search) applyFilters({ ...filters, search: undefined })
          }}
          onSearch={(search) => applyFilters({ ...filters, search: search.trim() || undefined })}
          style={{ width: 240 }}
        />
        <Select
          aria-label="Filter by task status"
          allowClear
          placeholder="All statuses"
          options={statusOptions}
          value={filters.status}
          onChange={(status?: TaskStatus) => applyFilters({ ...filters, status })}
          style={{ width: 160 }}
        />
        <Select
          aria-label="Filter by task priority"
          allowClear
          placeholder="All priorities"
          options={priorityOptions}
          value={filters.priority}
          onChange={(priority?: TaskPriority) => applyFilters({ ...filters, priority })}
          style={{ width: 160 }}
        />
      </Space>
      <Table<Task>
        aria-label="Tasks"
        rowKey="id"
        loading={loading}
        locale={{ emptyText: <Empty description={error ? 'Retry loading tasks to continue.' : 'No tasks found.'} /> }}
        dataSource={tasks}
        scroll={{ x: 1100 }}
        columns={columns}
        pagination={{
          current: pagination.page,
          pageSize: pagination.limit,
          total: pagination.total,
          showSizeChanger: true,
          pageSizeOptions: [10, 20, 50, 100],
          showTotal: (total) => `${total} task${total === 1 ? '' : 's'}`,
        }}
        onChange={(nextPagination) => void loadTasks(nextPagination.current ?? 1, nextPagination.pageSize ?? pagination.limit, filters)}
      />
    </Card>
    <Modal title={editingTask ? 'Edit task' : 'Add task'} open={isModalOpen} onCancel={closeModal} onOk={() => void saveTask()} okText={editingTask ? 'Save changes' : 'Create task'} confirmLoading={submitting} forceRender>
      <Form form={form} layout="vertical" requiredMark="optional">
        <Form.Item name="title" label="Title" rules={[{ required: true, whitespace: true, max: 255, message: 'Enter a task title (up to 255 characters).' }]}>
          <Input autoFocus />
        </Form.Item>
        <Form.Item name="description" label="Description">
          <Input.TextArea rows={4} maxLength={65535} />
        </Form.Item>
        <Form.Item name="status" label="Status" rules={[{ required: true, message: 'Select a status.' }]}>
          <Select options={statusOptions} />
        </Form.Item>
        <Form.Item name="priority" label="Priority" rules={[{ required: true, message: 'Select a priority.' }]}>
          <Select options={priorityOptions} />
        </Form.Item>
        <Form.Item name="customer_id" label="Customer">
          <Select
            allowClear
            showSearch
            optionFilterProp="label"
            loading={customersLoading}
            disabled={customersLoading || Boolean(customersError)}
            placeholder="Unassigned"
            options={customers.map((customer) => ({ value: customer.id, label: `${customer.name} · ${customer.company}` }))}
          />
        </Form.Item>
        <Form.Item name="due_date" label="Due date">
          <Input type="date" />
        </Form.Item>
      </Form>
    </Modal>
  </>
}
