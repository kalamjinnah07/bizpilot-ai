import { DeleteOutlined, EditOutlined, PlusOutlined, ReloadOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Empty, Form, Input, message, Modal, Popconfirm, Select, Space, Table, Tag } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { useCallback, useEffect, useState } from 'react'
import { createCustomer, deleteCustomer, getCustomers, updateCustomer } from '../api/customers'
import { PageHeader } from '../components/PageHeader'
import type { Customer, CustomerInput, CustomerPagination, CustomerStatus } from '../types/customer'

interface CustomerFormValues { name: string; email: string; company: string; phone?: string; status: CustomerStatus }

const initialPagination: CustomerPagination = { page: 1, limit: 20, total: 0, totalPages: 0 }

export function CustomersPage() {
  const [customers, setCustomers] = useState<Customer[]>([])
  const [pagination, setPagination] = useState<CustomerPagination>(initialPagination)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [editingCustomer, setEditingCustomer] = useState<Customer | null>(null)
  const [form] = Form.useForm<CustomerFormValues>()

  const loadCustomers = useCallback(async (page = 1, limit = 20) => {
    setLoading(true)
    setError(null)
    try {
      const result = await getCustomers(page, limit)
      setCustomers(result.items)
      setPagination(result.pagination)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Unable to load customers.')
    } finally { setLoading(false) }
  }, [])

  useEffect(() => { void loadCustomers() }, [loadCustomers])

  const openCreateModal = () => {
    setEditingCustomer(null)
    form.resetFields()
    form.setFieldsValue({ status: 'active' })
    setIsModalOpen(true)
  }

  const openEditModal = (customer: Customer) => {
    setEditingCustomer(customer)
    form.setFieldsValue({ name: customer.name, email: customer.email, company: customer.company, phone: customer.phone ?? '', status: customer.status })
    setIsModalOpen(true)
  }

  const closeModal = () => {
    if (!submitting) setIsModalOpen(false)
  }

  const saveCustomer = async () => {
    try {
      const values = await form.validateFields()
      const input: CustomerInput = { ...values, phone: values.phone?.trim() || null }
      setSubmitting(true)
      if (editingCustomer) {
        await updateCustomer(editingCustomer.id, input)
        message.success('Customer updated successfully.')
      } else {
        await createCustomer(input)
        message.success('Customer created successfully.')
      }
      setIsModalOpen(false)
      await loadCustomers(editingCustomer ? pagination.page : 1, pagination.limit)
    } catch (requestError) {
      if (requestError instanceof Error) message.error(requestError.message)
    } finally { setSubmitting(false) }
  }

  const removeCustomer = async (customer: Customer) => {
    setDeletingId(customer.id)
    try {
      await deleteCustomer(customer.id)
      message.success('Customer deleted successfully.')
      const nextPage = customers.length === 1 && pagination.page > 1 ? pagination.page - 1 : pagination.page
      await loadCustomers(nextPage, pagination.limit)
    } catch (requestError) {
      message.error(requestError instanceof Error ? requestError.message : 'Unable to delete customer.')
    } finally { setDeletingId(null) }
  }

  const columns: ColumnsType<Customer> = [
    { title: 'Customer', dataIndex: 'name', key: 'name' },
    { title: 'Company', dataIndex: 'company', key: 'company' },
    { title: 'Email', dataIndex: 'email', key: 'email' },
    { title: 'Phone', dataIndex: 'phone', key: 'phone', render: (phone: string | null) => phone ?? '—' },
    { title: 'Status', dataIndex: 'status', key: 'status', render: (status: CustomerStatus) => <Tag color={status === 'active' ? 'success' : 'default'}>{status}</Tag> },
    { title: 'Actions', key: 'actions', fixed: 'right', render: (_, customer) => <Space size="small"><Button type="link" icon={<EditOutlined />} onClick={() => openEditModal(customer)} aria-label={`Edit ${customer.name}`}>Edit</Button><Popconfirm title="Delete customer?" description="This cannot be undone." okText="Delete" okButtonProps={{ danger: true, loading: deletingId === customer.id }} onConfirm={() => void removeCustomer(customer)}><Button type="link" danger icon={<DeleteOutlined />} loading={deletingId === customer.id} aria-label={`Delete ${customer.name}`}>Delete</Button></Popconfirm></Space> },
  ]

  return <><PageHeader title="Customers" description="Manage the people and businesses you serve." dataLabel={null} action={<Button type="primary" icon={<PlusOutlined />} onClick={openCreateModal}>Add customer</Button>} />
    {error && <Alert type="error" showIcon message="Customers could not be loaded" description={error} action={<Button size="small" icon={<ReloadOutlined />} onClick={() => void loadCustomers(pagination.page, pagination.limit)}>Retry</Button>} style={{ marginBottom: 18 }} />}
    <Card className="section-card"><Table<Customer> aria-label="Customers" rowKey="id" loading={loading} locale={{ emptyText: <Empty description={error ? 'Retry loading customers to continue.' : 'No customers found.'} /> }} dataSource={customers} scroll={{ x: 850 }} columns={columns} pagination={{ current: pagination.page, pageSize: pagination.limit, total: pagination.total, showSizeChanger: true, showTotal: (total) => `${total} customer${total === 1 ? '' : 's'}` }} onChange={(nextPagination) => void loadCustomers(nextPagination.current ?? 1, nextPagination.pageSize ?? pagination.limit)} /></Card>
    <Modal title={editingCustomer ? 'Edit customer' : 'Add customer'} open={isModalOpen} onCancel={closeModal} onOk={() => void saveCustomer()} okText={editingCustomer ? 'Save changes' : 'Create customer'} confirmLoading={submitting} destroyOnClose>
      <Form form={form} layout="vertical" requiredMark="optional">
        <Form.Item name="name" label="Name" rules={[{ required: true, whitespace: true, max: 120, message: 'Enter a customer name (up to 120 characters).' }]}><Input autoFocus /></Form.Item>
        <Form.Item name="email" label="Email" rules={[{ required: true, type: 'email', max: 190, message: 'Enter a valid email address.' }]}><Input /></Form.Item>
        <Form.Item name="company" label="Company" rules={[{ required: true, whitespace: true, max: 160, message: 'Enter a company name (up to 160 characters).' }]}><Input /></Form.Item>
        <Form.Item name="phone" label="Phone" rules={[{ max: 30, message: 'Use no more than 30 characters.' }]}><Input /></Form.Item>
        <Form.Item name="status" label="Status" rules={[{ required: true }]}><Select options={[{ value: 'active', label: 'Active' }, { value: 'inactive', label: 'Inactive' }]} /></Form.Item>
      </Form>
    </Modal>
  </>
}
