import { Request, Response, NextFunction } from 'express';
import jwt from 'jsonwebtoken';
import { Role } from '@prisma/client';
import { ENV } from '../config/env';
import { AppError } from './error';
import { prisma } from '../config/db';

export interface AuthUser {
  id: string;
  email: string;
  role: Role;
  profileId: string;
  name: string;
}

declare global {
  namespace Express {
    interface Request {
      user?: AuthUser;
    }
  }
}

export async function authenticateToken(req: Request, res: Response, next: NextFunction) {
  try {
    // Check HTTP-only cookie first, fallback to Authorization header
    let token = req.cookies?.foodloop_token;
    if (!token && req.headers.authorization && req.headers.authorization.startsWith('Bearer ')) {
      token = req.headers.authorization.split(' ')[1];
    }

    if (!token) {
      return next(new AppError('Authentication required. Please log in.', 401));
    }

    let decoded: any;
    try {
      decoded = jwt.verify(token, ENV.JWT_SECRET);
    } catch (err: any) {
      if (err.name === 'TokenExpiredError') {
        return next(new AppError('Your session has expired. Please log in again.', 401));
      }
      return next(new AppError('Invalid authentication token.', 401));
    }

    if (!decoded || !decoded.userId) {
      return next(new AppError('Invalid token payload.', 401));
    }

    // Retrieve active user from database with role profile
    const user = await prisma.user.findUnique({
      where: { id: decoded.userId },
      include: {
        studentProfile: true,
        providerProfile: true,
        recipientProfile: true,
      },
    });

    if (!user || !user.isActive) {
      return next(new AppError('Account not found or inactive.', 401));
    }

    let profileId = '';
    let name = '';

    if (user.role === Role.STUDENT && user.studentProfile) {
      profileId = user.studentProfile.id;
      name = user.studentProfile.fullName;
    } else if (user.role === Role.FOOD_PROVIDER && user.providerProfile) {
      profileId = user.providerProfile.id;
      name = user.providerProfile.organizationName;
    } else if (user.role === Role.RECIPIENT_ORGANIZATION && user.recipientProfile) {
      profileId = user.recipientProfile.id;
      name = user.recipientProfile.organizationName;
    }

    req.user = {
      id: user.id,
      email: user.email,
      role: user.role,
      profileId,
      name,
    };

    next();
  } catch (error) {
    next(error);
  }
}

export function authorizeRole(...allowedRoles: Role[]) {
  return (req: Request, res: Response, next: NextFunction) => {
    if (!req.user) {
      return next(new AppError('Authentication required.', 401));
    }

    if (!allowedRoles.includes(req.user.role)) {
      return next(
        new AppError(
          `Access forbidden: Role '${req.user.role}' is not authorized to access this resource.`,
          403
        )
      );
    }

    next();
  };
}
