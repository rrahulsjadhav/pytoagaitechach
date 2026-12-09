import { useLocation } from 'react-router-dom'

export default function CurrentPath() {
  const { pathname } = useLocation()
  return <output data-testid="current-path">{pathname}</output>
}
