import { useQuery } from '@tanstack/react-query'
import { api } from '../../api/client'

export function useHealth() {
  return useQuery({
    queryKey: ['health'],
    queryFn: async () => {
      const { data } = await api.GET('/api/v1/health/')
      if (!data) throw new Error('Health check failed')
      return data
    },
  })
}
