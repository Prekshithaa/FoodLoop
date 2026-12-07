import bcrypt from 'bcryptjs';
import jwt from 'jsonwebtoken';
import { Role } from '@prisma/client';
import { prisma } from '../config/db';
import { ENV } from '../config/env';
import { AppError } from '../middleware/error';

export function generateToken(userId: string, role: Role): string {
  return jwt.sign({ userId, role }, ENV.JWT_SECRET, {
    expiresIn: ENV.JWT_EXPIRES_IN as jwt.SignOptions['expiresIn'],
  });
}

export async function registerStudent(data: {
  fullName: string;
  email: string;
  password: string;
  college: string;
  contactNumber: string;
}) {
  const existing = await prisma.user.findUnique({
    where: { email: data.email.toLowerCase() },
  });

  if (existing) {
    throw new AppError('An account with this email address already exists.', 409);
  }

  const passwordHash = await bcrypt.hash(data.password, 10);

  const user = await prisma.user.create({
    data: {
      email: data.email.toLowerCase(),
      passwordHash,
      role: Role.STUDENT,
      studentProfile: {
        create: {
          fullName: data.fullName,
          college: data.college,
          contactNumber: data.contactNumber,
        },
      },
    },
    include: {
      studentProfile: true,
    },
  });

  const token = generateToken(user.id, user.role);

  return {
    user: {
      id: user.id,
      email: user.email,
      role: user.role,
      profileId: user.studentProfile?.id,
      name: user.studentProfile?.fullName,
      college: user.studentProfile?.college,
      contactNumber: user.studentProfile?.contactNumber,
    },
    token,
  };
}

export async function registerProvider(data: {
  organizationName: string;
  email: string;
  password: string;
  organizationType: string;
  address: string;
  contactNumber: string;
}) {
  const existing = await prisma.user.findUnique({
    where: { email: data.email.toLowerCase() },
  });

  if (existing) {
    throw new AppError('An account with this email address already exists.', 409);
  }

  const passwordHash = await bcrypt.hash(data.password, 10);

  const user = await prisma.user.create({
    data: {
      email: data.email.toLowerCase(),
      passwordHash,
      role: Role.FOOD_PROVIDER,
      providerProfile: {
        create: {
          organizationName: data.organizationName,
          organizationType: data.organizationType,
          address: data.address,
          contactNumber: data.contactNumber,
        },
      },
    },
    include: {
      providerProfile: true,
    },
  });

  const token = generateToken(user.id, user.role);

  return {
    user: {
      id: user.id,
      email: user.email,
      role: user.role,
      profileId: user.providerProfile?.id,
      name: user.providerProfile?.organizationName,
      organizationType: user.providerProfile?.organizationType,
      address: user.providerProfile?.address,
      contactNumber: user.providerProfile?.contactNumber,
    },
    token,
  };
}

export async function registerRecipient(data: {
  organizationName: string;
  email: string;
  password: string;
  organizationType: string;
  address: string;
  contactNumber: string;
}) {
  const existing = await prisma.user.findUnique({
    where: { email: data.email.toLowerCase() },
  });

  if (existing) {
    throw new AppError('An account with this email address already exists.', 409);
  }

  const passwordHash = await bcrypt.hash(data.password, 10);

  const user = await prisma.user.create({
    data: {
      email: data.email.toLowerCase(),
      passwordHash,
      role: Role.RECIPIENT_ORGANIZATION,
      recipientProfile: {
        create: {
          organizationName: data.organizationName,
          organizationType: data.organizationType,
          address: data.address,
          contactNumber: data.contactNumber,
        },
      },
    },
    include: {
      recipientProfile: true,
    },
  });

  const token = generateToken(user.id, user.role);

  return {
    user: {
      id: user.id,
      email: user.email,
      role: user.role,
      profileId: user.recipientProfile?.id,
      name: user.recipientProfile?.organizationName,
      organizationType: user.recipientProfile?.organizationType,
      address: user.recipientProfile?.address,
      contactNumber: user.recipientProfile?.contactNumber,
    },
    token,
  };
}

export async function loginUser(data: { email: string; password: string }) {
  const user = await prisma.user.findUnique({
    where: { email: data.email.toLowerCase() },
    include: {
      studentProfile: true,
      providerProfile: true,
      recipientProfile: true,
    },
  });

  if (!user || !user.isActive) {
    throw new AppError('Invalid email or password.', 401);
  }

  const isMatch = await bcrypt.compare(data.password, user.passwordHash);
  if (!isMatch) {
    throw new AppError('Invalid email or password.', 401);
  }

  const token = generateToken(user.id, user.role);

  let profileId = '';
  let name = '';
  let extra: any = {};

  if (user.role === Role.STUDENT && user.studentProfile) {
    profileId = user.studentProfile.id;
    name = user.studentProfile.fullName;
    extra = { college: user.studentProfile.college, contactNumber: user.studentProfile.contactNumber };
  } else if (user.role === Role.FOOD_PROVIDER && user.providerProfile) {
    profileId = user.providerProfile.id;
    name = user.providerProfile.organizationName;
    extra = {
      organizationType: user.providerProfile.organizationType,
      address: user.providerProfile.address,
      contactNumber: user.providerProfile.contactNumber,
    };
  } else if (user.role === Role.RECIPIENT_ORGANIZATION && user.recipientProfile) {
    profileId = user.recipientProfile.id;
    name = user.recipientProfile.organizationName;
    extra = {
      organizationType: user.recipientProfile.organizationType,
      address: user.recipientProfile.address,
      contactNumber: user.recipientProfile.contactNumber,
    };
  }

  return {
    user: {
      id: user.id,
      email: user.email,
      role: user.role,
      profileId,
      name,
      ...extra,
    },
    token,
  };
}

export async function getCurrentUser(userId: string) {
  const user = await prisma.user.findUnique({
    where: { id: userId },
    include: {
      studentProfile: true,
      providerProfile: true,
      recipientProfile: true,
    },
  });

  if (!user || !user.isActive) {
    throw new AppError('User not found or account inactive.', 404);
  }

  let profileId = '';
  let name = '';
  let extra: any = {};

  if (user.role === Role.STUDENT && user.studentProfile) {
    profileId = user.studentProfile.id;
    name = user.studentProfile.fullName;
    extra = { college: user.studentProfile.college, contactNumber: user.studentProfile.contactNumber };
  } else if (user.role === Role.FOOD_PROVIDER && user.providerProfile) {
    profileId = user.providerProfile.id;
    name = user.providerProfile.organizationName;
    extra = {
      organizationType: user.providerProfile.organizationType,
      address: user.providerProfile.address,
      contactNumber: user.providerProfile.contactNumber,
    };
  } else if (user.role === Role.RECIPIENT_ORGANIZATION && user.recipientProfile) {
    profileId = user.recipientProfile.id;
    name = user.recipientProfile.organizationName;
    extra = {
      organizationType: user.recipientProfile.organizationType,
      address: user.recipientProfile.address,
      contactNumber: user.recipientProfile.contactNumber,
    };
  }

  return {
    id: user.id,
    email: user.email,
    role: user.role,
    profileId,
    name,
    ...extra,
  };
}
