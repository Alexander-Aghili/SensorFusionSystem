#include <ssatc/matrix.h>

#include <math.h>

void matrix3x3_set_identity(Matrix3x3 *m)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            m->data[i][j] = (i == j) ? 1.0 : 0.0;
        }
    }
}

void matrix3x3_set_zero(Matrix3x3 *m)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            m->data[i][j] = 0.0;
        }
    }
}

void matrix3x3_copy(Matrix3x3 *dest, const Matrix3x3 *src)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            dest->data[i][j] = src->data[i][j];
        }
    }
}

void matrix3x3_add(Matrix3x3 *dest, const Matrix3x3 *src)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            dest->data[i][j] += src->data[i][j];
        }
    }
}

void matrix3x3_sub(Matrix3x3 *dest, const Matrix3x3 *src)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            dest->data[i][j] -= src->data[i][j];
        }
    }
}

void matrix3x3_mul(Matrix3x3 *dest, const Matrix3x3 *a, const Matrix3x3 *b)
{
    Matrix3x3 tmp;
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            double sum = 0.0;
            for (int k = 0; k < SSATC_MEAS_DIM; ++k) {
                sum += a->data[i][k] * b->data[k][j];
            }
            tmp.data[i][j] = sum;
        }
    }
    matrix3x3_copy(dest, &tmp);
}

void matrix3x3_mul_scalar(Matrix3x3 *dest, double scalar)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            dest->data[i][j] *= scalar;
        }
    }
}

double matrix3x3_determinant(const Matrix3x3 *m)
{
    return m->data[0][0] * m->data[1][1] * m->data[2][2]
        + m->data[0][1] * m->data[1][2] * m->data[2][0]
        + m->data[0][2] * m->data[1][0] * m->data[2][1]
        - m->data[0][2] * m->data[1][1] * m->data[2][0]
        - m->data[0][1] * m->data[1][0] * m->data[2][2]
        - m->data[0][0] * m->data[1][2] * m->data[2][1];
}

bool matrix3x3_inverse(Matrix3x3 *dest, const Matrix3x3 *m)
{
    double det = matrix3x3_determinant(m);
    if (fabs(det) < SSATC_MATRIX_SINGULAR_EPS) {
        return false;
    }
    double inv_det = 1.0 / det;
    Matrix3x3 tmp;
    tmp.data[0][0] = (m->data[1][1] * m->data[2][2]
                      - m->data[1][2] * m->data[2][1]) * inv_det;
    tmp.data[0][1] = (m->data[0][2] * m->data[2][1]
                      - m->data[0][1] * m->data[2][2]) * inv_det;
    tmp.data[0][2] = (m->data[0][1] * m->data[1][2]
                      - m->data[0][2] * m->data[1][1]) * inv_det;
    tmp.data[1][0] = (m->data[1][2] * m->data[2][0]
                      - m->data[1][0] * m->data[2][2]) * inv_det;
    tmp.data[1][1] = (m->data[0][0] * m->data[2][2]
                      - m->data[0][2] * m->data[2][0]) * inv_det;
    tmp.data[1][2] = (m->data[0][2] * m->data[1][0]
                      - m->data[0][0] * m->data[1][2]) * inv_det;
    tmp.data[2][0] = (m->data[1][0] * m->data[2][1]
                      - m->data[1][1] * m->data[2][0]) * inv_det;
    tmp.data[2][1] = (m->data[0][1] * m->data[2][0]
                      - m->data[0][0] * m->data[2][1]) * inv_det;
    tmp.data[2][2] = (m->data[0][0] * m->data[1][1]
                      - m->data[0][1] * m->data[1][0]) * inv_det;
    matrix3x3_copy(dest, &tmp);
    return true;
}

void matrix3x3_mul_vector3(Vector3 *dest, const Matrix3x3 *m,
                           const Vector3 *v)
{
    Vector3 tmp;
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        double sum = 0.0;
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            sum += m->data[i][j] * v->data[j];
        }
        tmp.data[i] = sum;
    }
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        dest->data[i] = tmp.data[i];
    }
}

double matrix3x3_quadratic_form(const Matrix3x3 *m, const Vector3 *v)
{
    Vector3 mv;
    matrix3x3_mul_vector3(&mv, m, v);
    double sum = 0.0;
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        sum += v->data[i] * mv.data[i];
    }
    return sum;
}

void matrix6x6_set_identity(Matrix6x6 *m)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            m->data[i][j] = (i == j) ? 1.0 : 0.0;
        }
    }
}

void matrix6x6_set_zero(Matrix6x6 *m)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            m->data[i][j] = 0.0;
        }
    }
}

void matrix6x6_copy(Matrix6x6 *dest, const Matrix6x6 *src)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            dest->data[i][j] = src->data[i][j];
        }
    }
}

void matrix6x6_add(Matrix6x6 *dest, const Matrix6x6 *src)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            dest->data[i][j] += src->data[i][j];
        }
    }
}

void matrix6x6_sub(Matrix6x6 *dest, const Matrix6x6 *src)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            dest->data[i][j] -= src->data[i][j];
        }
    }
}

void matrix6x6_mul(Matrix6x6 *dest, const Matrix6x6 *a, const Matrix6x6 *b)
{
    Matrix6x6 tmp;
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            double sum = 0.0;
            for (int k = 0; k < SSATC_STATE_DIM; ++k) {
                sum += a->data[i][k] * b->data[k][j];
            }
            tmp.data[i][j] = sum;
        }
    }
    matrix6x6_copy(dest, &tmp);
}

void matrix6x6_mul_scalar(Matrix6x6 *dest, double scalar)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            dest->data[i][j] *= scalar;
        }
    }
}

void matrix6x6_mul_vector6(Vector6 *dest, const Matrix6x6 *m,
                           const Vector6 *v)
{
    Vector6 tmp;
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        double sum = 0.0;
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            sum += m->data[i][j] * v->data[j];
        }
        tmp.data[i] = sum;
    }
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        dest->data[i] = tmp.data[i];
    }
}

void matrix6x3_set_zero(Matrix6x3 *m)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            m->data[i][j] = 0.0;
        }
    }
}

void matrix6x3_copy(Matrix6x3 *dest, const Matrix6x3 *src)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            dest->data[i][j] = src->data[i][j];
        }
    }
}

void matrix6x3_add(Matrix6x3 *dest, const Matrix6x3 *src)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            dest->data[i][j] += src->data[i][j];
        }
    }
}

void matrix6x3_sub(Matrix6x3 *dest, const Matrix6x3 *src)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            dest->data[i][j] -= src->data[i][j];
        }
    }
}

void matrix6x3_mul_scalar(Matrix6x3 *dest, double scalar)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            dest->data[i][j] *= scalar;
        }
    }
}

void matrix6x3_transpose(Matrix3x6 *dest, const Matrix6x3 *m)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            dest->data[i][j] = m->data[j][i];
        }
    }
}

void matrix6x3_mul_vector3(Vector6 *dest, const Matrix6x3 *m,
                           const Vector3 *v)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        double sum = 0.0;
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            sum += m->data[i][j] * v->data[j];
        }
        dest->data[i] = sum;
    }
}

void matrix3x6_set_zero(Matrix3x6 *m)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            m->data[i][j] = 0.0;
        }
    }
}

void matrix3x6_copy(Matrix3x6 *dest, const Matrix3x6 *src)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            dest->data[i][j] = src->data[i][j];
        }
    }
}

void matrix3x6_add(Matrix3x6 *dest, const Matrix3x6 *src)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            dest->data[i][j] += src->data[i][j];
        }
    }
}

void matrix3x6_sub(Matrix3x6 *dest, const Matrix3x6 *src)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            dest->data[i][j] -= src->data[i][j];
        }
    }
}

void matrix3x6_mul_scalar(Matrix3x6 *dest, double scalar)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            dest->data[i][j] *= scalar;
        }
    }
}

void matrix3x6_transpose(Matrix6x3 *dest, const Matrix3x6 *m)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            dest->data[i][j] = m->data[j][i];
        }
    }
}

void matrix3x6_mul_vector6(Vector3 *dest, const Matrix3x6 *m,
                           const Vector6 *v)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        double sum = 0.0;
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            sum += m->data[i][j] * v->data[j];
        }
        dest->data[i] = sum;
    }
}

void matrix6x3_mul_3x6(Matrix6x6 *dest, const Matrix6x3 *a,
                       const Matrix3x6 *b)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            double sum = 0.0;
            for (int k = 0; k < SSATC_MEAS_DIM; ++k) {
                sum += a->data[i][k] * b->data[k][j];
            }
            dest->data[i][j] = sum;
        }
    }
}

void matrix3x6_mul_6x3(Matrix3x3 *dest, const Matrix3x6 *a,
                       const Matrix6x3 *b)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            double sum = 0.0;
            for (int k = 0; k < SSATC_STATE_DIM; ++k) {
                sum += a->data[i][k] * b->data[k][j];
            }
            dest->data[i][j] = sum;
        }
    }
}

void matrix6x6_mul_6x3(Matrix6x3 *dest, const Matrix6x6 *a,
                       const Matrix6x3 *b)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            double sum = 0.0;
            for (int k = 0; k < SSATC_STATE_DIM; ++k) {
                sum += a->data[i][k] * b->data[k][j];
            }
            dest->data[i][j] = sum;
        }
    }
}

void matrix3x6_mul_6x6(Matrix3x6 *dest, const Matrix3x6 *a,
                       const Matrix6x6 *b)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        for (int j = 0; j < SSATC_STATE_DIM; ++j) {
            double sum = 0.0;
            for (int k = 0; k < SSATC_STATE_DIM; ++k) {
                sum += a->data[i][k] * b->data[k][j];
            }
            dest->data[i][j] = sum;
        }
    }
}

void matrix6x3_mul_3x3(Matrix6x3 *dest, const Matrix6x3 *a,
                       const Matrix3x3 *b)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        for (int j = 0; j < SSATC_MEAS_DIM; ++j) {
            double sum = 0.0;
            for (int k = 0; k < SSATC_MEAS_DIM; ++k) {
                sum += a->data[i][k] * b->data[k][j];
            }
            dest->data[i][j] = sum;
        }
    }
}

void vector3_sub(Vector3 *dest, const Vector3 *a, const Vector3 *b)
{
    for (int i = 0; i < SSATC_MEAS_DIM; ++i) {
        dest->data[i] = a->data[i] - b->data[i];
    }
}

void vector6_add(Vector6 *dest, const Vector6 *a, const Vector6 *b)
{
    for (int i = 0; i < SSATC_STATE_DIM; ++i) {
        dest->data[i] = a->data[i] + b->data[i];
    }
}
