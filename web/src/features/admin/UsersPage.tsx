import {
  Badge,
  Box,
  Button,
  Group,
  NativeSelect,
  SegmentedControl,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { UsersRound } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { apiGet, apiPost } from '../../api/client';
import type { AdminUser, AdminUserList } from '../../api/types';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { usePageTitle } from '../../components/usePageTitle';
import { EmptyQueueIllustration } from '../../graphics/Illustrations';

type Filter = 'PENDING' | 'ACTIVE' | 'BLOCKED' | 'ALL';
const FILTERS: Filter[] = ['PENDING', 'ACTIVE', 'BLOCKED', 'ALL'];
const ROLES = ['CUSTOMER', 'ANALYST', 'ADMIN'] as const;

/** Accounts (admin only, decision 118): new logins wait as PENDING until an administrator
 *  links them to a customer; roles and blocking also happen here. The API checks every
 *  change again (role ADMIN, nobody changes their own account). */
export default function UsersPage() {
  const { t } = useTranslation();
  usePageTitle(t('admin.title'));
  const [filter, setFilter] = useState<Filter>('PENDING');
  const queryClient = useQueryClient();
  const users = useQuery({
    queryKey: ['admin-users', filter],
    queryFn: ({ signal }) =>
      apiGet<AdminUserList>(
        `/v1/admin/users${filter === 'ALL' ? '' : `?status=${filter}`}`,
        signal,
      ),
  });
  const change = useMutation({
    mutationFn: ({ path, body }: { path: string; body?: unknown }) =>
      apiPost<AdminUser>(path, body),
    onSuccess: (answer) => {
      notifications.show({ message: t('admin.saved', { email: answer.data.email }) });
      void queryClient.invalidateQueries({ queryKey: ['admin-users'] });
    },
  });
  return (
    <Stack gap="lg">
      <Group gap="sm" wrap="nowrap" align="flex-start">
        <span className="icon-tile">
          <UsersRound size={22} aria-hidden />
        </span>
        <Stack gap={2}>
          <Title order={1}>{t('admin.title')}</Title>
          <Text c="dimmed">{t('admin.lead')}</Text>
        </Stack>
      </Group>
      <SegmentedControl
        aria-label={t('admin.filter')}
        value={filter}
        onChange={(v) => setFilter(v as Filter)}
        data={FILTERS.map((v) => ({ value: v, label: t(`admin.status.${v}`) }))}
        maw={520}
      />
      {change.error && <ErrorAlert error={change.error} />}
      {users.isPending ? (
        <Loading />
      ) : users.error ? (
        <ErrorAlert error={users.error} onRetry={() => void users.refetch()} />
      ) : users.data.items.length === 0 ? (
        <Stack align="center" gap="sm" py="xl" className="surface">
          <EmptyQueueIllustration />
          <Text data-testid="admin-empty" fw={600}>
            {t('admin.empty')}
          </Text>
        </Stack>
      ) : (
        <Box className="surface" style={{ overflow: 'hidden' }}>
          <Table.ScrollContainer minWidth={900}>
            <Table aria-label={t('admin.title')} verticalSpacing="sm" highlightOnHover>
              <Table.Thead bg="var(--fq-bg)">
                <Table.Tr>
                  <Table.Th>{t('admin.email')}</Table.Th>
                  <Table.Th>{t('admin.statusLabel')}</Table.Th>
                  <Table.Th>{t('admin.customer')}</Table.Th>
                  <Table.Th>{t('admin.role')}</Table.Th>
                  <Table.Th>{t('admin.actions')}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {users.data.items.map((u) => (
                  <UserRow
                    key={u.user_id}
                    user={u}
                    busy={change.isPending}
                    onChange={(path, body) => change.mutate({ path, body })}
                  />
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Box>
      )}
    </Stack>
  );
}

function UserRow({
  user,
  busy,
  onChange,
}: {
  user: AdminUser;
  busy: boolean;
  onChange: (path: string, body?: unknown) => void;
}) {
  const { t } = useTranslation();
  const [customer, setCustomer] = useState(user.customer_id ?? user.suggested_customer_id ?? '');
  const base = `/v1/admin/users/${encodeURIComponent(user.user_id)}`;
  const hint =
    user.suggested_customer_id && !user.customer_id
      ? t('admin.suggested', {
          no: user.suggested_customer_id,
          name: user.suggested_customer_name ?? '',
        })
      : (user.customer_name ?? undefined);
  return (
    <Table.Tr data-testid={`user-${user.email}`}>
      <Table.Td>
        <Text size="sm" fw={500}>
          {user.email}
        </Text>
        <Text size="xs" c="dimmed">
          {user.name}
        </Text>
      </Table.Td>
      <Table.Td>
        <Badge variant="light" color="navy" radius="sm">
          {t(`admin.status.${user.status}`)}
        </Badge>
      </Table.Td>
      <Table.Td>
        <TextInput
          size="xs"
          aria-label={t('admin.customerFor', { email: user.email })}
          value={customer}
          onChange={(e) => setCustomer(e.currentTarget.value)}
          description={hint}
          maw={220}
          data-testid="link-customer"
        />
      </Table.Td>
      <Table.Td>
        <NativeSelect
          size="xs"
          aria-label={t('admin.roleFor', { email: user.email })}
          value={user.role}
          disabled={busy}
          onChange={(e) => onChange(`${base}/role`, { role: e.currentTarget.value })}
          data={ROLES.map((r) => ({ value: r, label: t(`admin.roles.${r}`) }))}
        />
      </Table.Td>
      <Table.Td>
        <Group gap="xs" wrap="nowrap">
          <Button
            size="xs"
            disabled={busy || !customer.trim()}
            onClick={() => onChange(`${base}/link`, { customer_id: customer.trim() })}
            data-testid="link"
          >
            {t('admin.link')}
          </Button>
          {user.status !== 'BLOCKED' && (
            <Button
              size="xs"
              color="red"
              variant="light"
              disabled={busy}
              onClick={() => onChange(`${base}/block`)}
              data-testid="block"
            >
              {t('admin.block')}
            </Button>
          )}
        </Group>
      </Table.Td>
    </Table.Tr>
  );
}
