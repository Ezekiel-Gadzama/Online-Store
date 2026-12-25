import apiClient from './client'

export interface OrderItem {
  product_id: number
  product_name: string
  quantity: number
  item_price: number
  item_total: number
  yandex_item_id?: number | null
  yandex_offer_id?: string | null
  activation_code_sent: boolean
  activation_key_id?: number | null
  email_template_id?: number | null
  documentation_id?: number | null
}

export interface Order {
  id: number
  yandex_order_id: string
  product_id: number
  product_name?: string
  customer_name?: string
  customer_email?: string
  customer_phone?: string
  quantity: number
  total_amount: number
  status: 'pending' | 'processing' | 'completed' | 'finished' | 'cancelled' | 'failed'
  yandex_status?: string | null
  activation_code_sent: boolean
  activation_code_sent_at?: string
  profit: number
  items?: OrderItem[]  // All products/items in this order
  items_count?: number  // Number of products in this order
  delivery_type?: 'DIGITAL' | 'DELIVERY' | null  // Delivery type from Yandex API
  digital_goods_type?: 'EMAIL' | 'ACTIVATION_CODE' | 'STEAM_GIFT' | 'CHAT' | null
  steam_link?: string | null
  requires_market_delivered?: boolean
  has_client?: boolean  // Whether a client already exists for this order
  created_at: string
  updated_at?: string
  completed_at?: string
  order_created_at?: string  // Actual order creation date from Yandex API
  marketplace?: string | null
  assigned_to_user_id?: number | null
  assigned_to_name?: string | null
  has_chat?: boolean | null
  greeting_retrying?: boolean
  greeting_last_error?: string | null
  next_greeting_retry_at?: string | null
}

export interface CompleteOrderResult {
  success: boolean
  message?: string
  greeting_retrying?: boolean
  auto_completed?: boolean
}

export const ordersApi = {
  getAll: async (params?: {
    status?: string
    start_date?: string
    end_date?: string
    skip?: number
    limit?: number
    refresh_status?: boolean
    is_digital?: boolean
    assigned_to?: string
  }) => {
    const response = await apiClient.get<Order[]>('/orders/', { params })
    return response.data
  },

  getPendingCounts: async () => {
    const response = await apiClient.get<{ digital: number; physical: number }>('/orders/pending-counts')
    return response.data
  },

  getStatusCounts: async (params?: { is_digital?: boolean; start_date?: string; end_date?: string }) => {
    const response = await apiClient.get<{ pending: number; processing: number; completed: number; cancelled: number; finished: number }>(
      '/orders/status-counts',
      { params }
    )
    return response.data
  },
  
  getById: async (id: number) => {
    const response = await apiClient.get<Order>(`/orders/${id}`)
    return response.data
  },
  
  fulfill: async (id: number) => {
    const response = await apiClient.post(`/orders/${id}/fulfill`)
    return response.data
  },
  
  complete: async (id: number, activationKeys?: Record<number, string>) => {
    const response = await apiClient.post<CompleteOrderResult>(
      `/orders/${id}/complete`,
      activationKeys ? { activation_keys: activationKeys } : undefined
    )
    return response.data
  },

  forceComplete: async (id: number, activationKeys?: Record<number, string>) => {
    const response = await apiClient.post<CompleteOrderResult>(
      `/orders/${id}/complete/force`,
      activationKeys ? { activation_keys: activationKeys } : undefined
    )
    return response.data
  },
  
  markFinished: async (id: number) => {
    const response = await apiClient.post(`/orders/${id}/mark-finished`)
    return response.data
  },

  cancel: async (id: number) => {
    const response = await apiClient.post(`/orders/${id}/cancel`)
    return response.data
  },

  markDeliveredOnMarket: async (id: number) => {
    const response = await apiClient.post(`/orders/${id}/mark-delivered`)
    return response.data
  },

  getAssignees: async (marketplace: string = 'yandex') => {
    const response = await apiClient.get<{ id: number; name: string | null; email: string; is_admin: boolean }[]>(
      '/orders/assignees',
      { params: { marketplace } },
    )
    return response.data
  },

  fulfillmentSnapshot: async (id: number) => {
    const response = await apiClient.get<{
      order_id: number
      marketplace: string
      marketplace_order_id: string
      codes: string[]
      slip: string
      activate_till?: string | null
      job_status?: string | null
      job_error?: string | null
      needs_3ds: boolean
      open_url: string
    }>(`/orders/${id}/fulfillment-snapshot`)
    return response.data
  },

  resumeSupplyAfter3ds: async (id: number) => {
    const response = await apiClient.post(`/orders/${id}/supply/resume-after-3ds`)
    return response.data
  },

  assignOrder: async (yandexOrderId: string, assignToUserId?: number) => {
    const response = await apiClient.post<{
      success: boolean
      assigned_to_user_id: number
      assigned_to_name: string | null
    }>(`/orders/by-yandex-id/${yandexOrderId}/assign`, {
      assign_to_user_id: assignToUserId ?? null,
    })
    return response.data
  },
}
