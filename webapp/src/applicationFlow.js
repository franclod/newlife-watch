export function businessFrance(job) {
  return /^https:\/\/mon-vie-via\.businessfrance\.fr\//i.test(job.url || '');
}

export function inTracking(status) {
  return ['applied', 'interview', 'offer', 'rejected'].includes(status);
}

export function approvalStatus(job) {
  return businessFrance(job) ? 'manual_submit' : 'approved';
}
