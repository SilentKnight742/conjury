import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'

export function useSpace(space: number) {
  const status = useQuery({ queryKey: ['status', space], queryFn: () => api.status(space) })
  const questions = useQuery({ queryKey: ['questions', space], queryFn: () => api.questions(space) })
  return { status, questions }
}
