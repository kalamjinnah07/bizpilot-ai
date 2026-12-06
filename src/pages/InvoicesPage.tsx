import { DeleteOutlined, EditOutlined, PlusOutlined, ReloadOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Empty, Form, Input, InputNumber, message, Modal, Popconfirm, Select, Space, Table, Tag } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { useCallback, useEffect, useState } from 'react'
import { createInvoice, deleteInvoice, getInvoices, updateInvoice } from '../api/invoices'
import { getCustomers } from '../api/customers'
import { PageHeader } from '../components/PageHeader'
import type { Customer } from '../types/customer'
import type { Invoice, InvoiceFilters, InvoiceInput, InvoicePagination, InvoiceStatus } from '../types/invoice'

interface InvoiceFormValues {
  invoice_number: string
  customer_id: number
  amount: number
  currency: string
  status: InvoiceStatus
  due_date: string
  paid_at?: string | null
}

const initialPagination: InvoicePagination = { page: 1, limit: 20, total: 0, totalPages: 0 }
const statusOptions = [
  { value: 'draft', label: 'Draft' },
  { value: 'pending', label: 'Pending' },
  { value: 'paid', label: 'Paid' },
  { value: 'overdue', label: 'Overdue' },
  { value: 'cancelled', label: 'Cancelled' },
]
const statusColors: Record<InvoiceStatus, string> = {
  draft: 'default',
  pending: 'processing',
  paid: 'success',
  overdue: 'error',
  cancelled: 'warning',
}

async function getAllCustomers(): Promise<Customer[]> {
  const firstPage = await getCustomers(1, 100)
  const remainingPages = await Promise.all(
    Array.from({ length: Math.max(0, firstPage.pagination.totalPages - 1) }, (_, index) => getCustomers(index + 2, 100)),
  )
  return [...firstPage.items, ...remainingPages.flatMap((result) => result.items)]
}

function formatAmount(amount: string, currency: string): string {
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency }).format(Number(amount))
}

export function InvoicesPage() {
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [customers, setCustomers] = useState<Customer[]>([])
  const [pagination, setPagination] = useState<InvoicePagination>(initialPagination)
  const [filters, setFilters] = useState<InvoiceFilters>({})
  const [searchText, setSearchText] = useState('')
  const [loading, setLoading] = useState(true)
  const [customersLoading, setCustomersLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [customersError, setCustomersError] = useState<string | null>(null)
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [editingInvoice, setEditingInvoice] = useState<Invoice | null>(null)
  const [form] = Form.useForm<InvoiceFormValues>()

  const loadInvoices = useCallback(async (page = 1, limit = pagination.limit, nextFilters = filters) => {
    setLoading(true)
    setError(null)
    try {
      const result = await getInvoices(page, limit, nextFilters)
      setInvoices(result.items)
      setPagination(result.pagination)
    } catch (requestError) {
      setInvoices([])
      setError(requestError instanceof Error ? requestError.message : 'Unable to load invoices.')
    } finally { setLoading(false) }
  }, [filters, pagination.limit])

  const loadCustomers = useCallback(async () => {
    setCustomersLoading(true)
    setCustomersError(null)
    try {
      setCustomers(await getAllCustomers())
    } catch (requestError) {
      setCustomersError(requestError instanceof Error ? requestError.message : 'Unable to load customers.')
    } finally { setCustomersLoading(false) }
  }, [])

  useEffect(() => { void loadInvoices() }, [loadInvoices])
  useEffect(() => { void loadCustomers() }, [loadCustomers])

  const openCreateModal = () => {
    setEditingInvoice(null)
    form.resetFields()
    form.setFieldsValue({ currency: 'INR', status: 'draft' })
    setIsModalOpen(true)
  }

  const openEditModal = (invoice: Invoice) => {
    setEditingInvoice(invoice)
    form.resetFields()
    form.setFieldsValue({
      invoice_number: invoice.invoice_number,
      customer_id: invoice.customer_id,
      amount: Number(invoice.amount),
      currency: invoice.currency,
      status: invoice.status,
      due_date: invoice.due_date,
      paid_at: invoice.paid_at?.slice(0, 16) ?? '',
    })
    setIsModalOpen(true)
  }

  const closeModal = () => {
    if (!submitting) setIsModalOpen(false)
  }

  const saveInvoice = async () => {
    try {
      const values = await form.validateFields()
      const input: InvoiceInput = { ...values, currency: values.currency.trim().toUpperCase(), paid_at: values.paid_at || null }
      setSubmitting(true)
      if (editingInvoice) {
        await updateInvoice(editingInvoice.id, input)
        message.success('Invoice updated successfully.')
      } else {
        await createInvoice(input)
        message.success('Invoice created successfully.')
      }
      setIsModalOpen(false)
      await loadInvoices(editingInvoice ? pagination.page : 1, pagination.limit, filters)
    } catch (requestError) {
      if (requestError instanceof Error) message.error(requestError.message)
    } finally { setSubmitting(false) }
  }

  const removeInvoice = async (invoice: Invoice) => {
    setDeletingId(invoice.id)
    try {
      await deleteInvoice(invoice.id)
      message.success('Invoice deleted successfully.')
      const nextPage = invoices.length === 1 && pagination.page > 1 ? pagination.page - 1 : pagination.page
      await loadInvoices(nextPage, pagination.limit, filters)
    } catch (requestError) {
      message.error(requestError instanceof Error ? requestError.message : 'Unable to delete invoice.')
    } finally { setDeletingId(null) }
  }

  const columns: ColumnsType<Invoice> = [
    { title: 'Invoice', dataIndex: 'invoice_number', key: 'invoice_number' },
    { title: 'Customer', dataIndex: 'customer_name', key: 'customer_name' },
    { title: 'Amount', dataIndex: 'amount', key: 'amount', render: (amount: string, invoice) => formatAmount(amount, invoice.currency) },
    { title: 'Due date', dataIndex: 'due_date', key: 'due_date' },
    { title: 'Status', dataIndex: 'status', key: 'status', render: (status: InvoiceStatus) => <Tag color={statusColors[status]}>{status.charAt(0).toUpperCase() + status.slice(1)}</Tag> },
    {
      title: 'Actions',
      key: 'actions',
      fixed: 'right',
      render: (_, invoice) => <Space size="small">
        <Button type="link" icon={<EditOutlined />} onClick={() => openEditModal(invoice)} aria-label={`Edit ${invoice.invoice_number}`}>Edit</Button>
        <Popconfirm title="Delete invoice?" description="This cannot be undone." okText="Delete" okButtonProps={{ danger: true, loading: deletingId === invoice.id }} onConfirm={() => void removeInvoice(invoice)}>
          <Button type="link" danger icon={<DeleteOutlined />} loading={deletingId === invoice.id} aria-label={`Delete ${invoice.invoice_number}`}>Delete</Button>
        </Popconfirm>
      </Space>,
    },
  ]

  const applyFilters = (nextFilters: InvoiceFilters) => {
    setFilters(nextFilters)
    void loadInvoices(1, pagination.limit, nextFilters)
  }

  return <>
    <PageHeader
      title="Invoices"
      description="Track invoices and follow up on outstanding payments."
      dataLabel={null}
      action={<Button type="primary" icon={<PlusOutlined />} onClick={openCreateModal} disabled={customersLoading || Boolean(customersError) || customers.length === 0}>Create invoice</Button>}
    />
    {error && <Alert type="error" showIcon message="Invoices could not be loaded" description={error} action={<Button size="small" icon={<ReloadOutlined />} onClick={() => void loadInvoices(pagination.page, pagination.limit, filters)}>Retry</Button>} style={{ marginBottom: 18 }} />}
    {customersError && <Alert type="error" showIcon message="Customers could not be loaded" description={customersError} action={<Button size="small" icon={<ReloadOutlined />} onClick={() => void loadCustomers()}>Retry</Button>} style={{ marginBottom: 18 }} />}
    {!customersLoading && !customersError && customers.length === 0 && <Alert type="info" showIcon message="Add a customer before creating an invoice." style={{ marginBottom: 18 }} />}
    <Card className="section-card">
      <Space wrap style={{ marginBottom: 16 }}>
        <Input.Search
          aria-label="Search invoice number"
          placeholder="Search invoice number"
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
          aria-label="Filter by invoice status"
          allowClear
          placeholder="All statuses"
          options={statusOptions}
          value={filters.status}
          onChange={(status?: InvoiceStatus) => applyFilters({ ...filters, status })}
          style={{ width: 160 }}
        />
      </Space>
      <Table<Invoice>
        aria-label="Invoices"
        rowKey="id"
        loading={loading}
        locale={{ emptyText: <Empty description={error ? 'Retry loading invoices to continue.' : 'No invoices found.'} /> }}
        dataSource={invoices}
        scroll={{ x: 900 }}
        columns={columns}
        pagination={{
          current: pagination.page,
          pageSize: pagination.limit,
          total: pagination.total,
          showSizeChanger: true,
          pageSizeOptions: [10, 20, 50, 100],
          showTotal: (total) => `${total} invoice${total === 1 ? '' : 's'}`,
        }}
        onChange={(nextPagination) => void loadInvoices(nextPagination.current ?? 1, nextPagination.pageSize ?? pagination.limit, filters)}
      />
    </Card>
    <Modal title={editingInvoice ? 'Edit invoice' : 'Create invoice'} open={isModalOpen} onCancel={closeModal} onOk={() => void saveInvoice()} okText={editingInvoice ? 'Save changes' : 'Create invoice'} confirmLoading={submitting} forceRender>
      <Form form={form} layout="vertical" requiredMark="optional">
        <Form.Item name="invoice_number" label="Invoice number" rules={[{ required: true, whitespace: true, max: 40, message: 'Enter an invoice number (up to 40 characters).' }]}>
          <Input autoFocus />
        </Form.Item>
        <Form.Item name="customer_id" label="Customer" rules={[{ required: true, message: 'Select a customer.' }]}>
          <Select
            showSearch
            optionFilterProp="label"
            loading={customersLoading}
            disabled={customersLoading || Boolean(customersError)}
            placeholder="Select a customer"
            options={customers.map((customer) => ({ value: customer.id, label: `${customer.name} · ${customer.company}` }))}
          />
        </Form.Item>
        <Form.Item name="amount" label="Amount" rules={[{ required: true, type: 'number', min: 0.01, max: 9999999999.99, message: 'Enter an amount between 0.01 and 9,999,999,999.99.' }]}>
          <InputNumber min={0.01} max={9999999999.99} precision={2} style={{ width: '100%' }} />
        </Form.Item>
        <Form.Item name="currency" label="Currency" rules={[{ required: true, len: 3, message: 'Enter a three-letter currency code.' }]}>
          <Input maxLength={3} />
        </Form.Item>
        <Form.Item name="status" label="Status" rules={[{ required: true, message: 'Select a status.' }]}>
          <Select options={statusOptions} />
        </Form.Item>
        <Form.Item name="due_date" label="Due date" rules={[{ required: true, message: 'Select a due date.' }]}>
          <Input type="date" />
        </Form.Item>
        <Form.Item name="paid_at" label="Paid at">
          <Input type="datetime-local" />
        </Form.Item>
      </Form>
    </Modal>
  </>
}
