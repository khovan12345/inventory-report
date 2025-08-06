import React, { useEffect, useState } from 'react';
import { Bar, Pie } from 'react-chartjs-2';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  Title,
  Tooltip,
  Legend,
  ArcElement,
} from 'chart.js';
import { fetchInventory, fetchSummary } from './api';

// Register ChartJS modules
ChartJS.register(
  CategoryScale,
  LinearScale,
  BarElement,
  Title,
  Tooltip,
  Legend,
  ArcElement,
);

function App() {
  const [inventory, setInventory] = useState([]);
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    async function loadData() {
      try {
        const [inv, sum] = await Promise.all([
          fetchInventory(),
          fetchSummary(),
        ]);
        setInventory(inv);
        setSummary(sum);
      } catch (err) {
        console.error(err);
        setError(err.message);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  if (loading) {
    return (
      <div className="container text-center mt-5">
        <div className="spinner-border text-primary" role="status">
          <span className="visually-hidden">Loading...</span>
        </div>
        <p className="mt-3">Đang tải dữ liệu...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="container mt-5">
        <div className="alert alert-danger" role="alert">
          Lỗi khi tải dữ liệu: {error}
        </div>
      </div>
    );
  }

  // Compute top 10 products by stock
  const sorted = [...inventory].sort((a, b) => (b['Số lượng tồn'] || 0) - (a['Số lượng tồn'] || 0));
  const top10 = sorted.slice(0, 10);

  // Prepare group chart data
  const groupStats = summary.group_stats || [];
  const groupLabels = groupStats.map((g) => g['Nhóm SP']);
  const groupTotals = groupStats.map((g) => g['Tổng tồn kho']);
  const groupCounts = groupStats.map((g) => g['Số loại SP']);

  const barData = {
    labels: groupLabels,
    datasets: [
      {
        label: 'Tổng tồn kho',
        data: groupTotals,
      },
    ],
  };

  const pieData = {
    labels: groupLabels,
    datasets: [
      {
        data: groupCounts,
      },
    ],
  };

  return (
    <div className="container py-4">
      <div className="text-center mb-4">
        <h1 className="fw-bold"><i className="fa fa-cubes me-2"></i>Báo cáo tồn kho</h1>
        <p>Kho Hà Nội – ngày {new Date().toLocaleDateString('vi-VN')}</p>
      </div>

      {/* Summary cards */}
      <div className="row mb-4">
        <div className="col-md-4 mb-3">
          <div className="card shadow-sm">
            <div className="card-body text-center">
              <h2 className="text-primary">{summary.total_products}</h2>
              <p className="mb-0">Tổng loại sản phẩm</p>
            </div>
          </div>
        </div>
        <div className="col-md-4 mb-3">
          <div className="card shadow-sm">
            <div className="card-body text-center">
              <h2 className="text-success">{summary.total_inventory.toLocaleString()}</h2>
              <p className="mb-0">Tổng số lượng tồn</p>
            </div>
          </div>
        </div>
        <div className="col-md-4 mb-3">
          <div className="card shadow-sm">
            <div className="card-body text-center">
              <h2 className="text-danger">{summary.negative_count}</h2>
              <p className="mb-0">Sản phẩm tồn kho âm</p>
            </div>
          </div>
        </div>
      </div>
      <div className="row mb-4">
        <div className="col-md-4 mb-3">
          <div className="card shadow-sm">
            <div className="card-body text-center">
              <h2 className="text-warning">{summary.low_count}</h2>
              <p className="mb-0">Tồn kho thấp (&lt; {summary.thresholds.low})</p>
            </div>
          </div>
        </div>
        <div className="col-md-4 mb-3">
          <div className="card shadow-sm">
            <div className="card-body text-center">
              <h2 className="text-warning">{summary.high_count}</h2>
              <p className="mb-0">Tồn kho cao (&gt; {summary.thresholds.high})</p>
            </div>
          </div>
        </div>
        <div className="col-md-4 mb-3">
          <div className="card shadow-sm">
            <div className="card-body text-center">
              <h2 className="text-info">{summary.avg_inventory.toFixed(1)}</h2>
              <p className="mb-0">Trung bình tồn/SP</p>
            </div>
          </div>
        </div>
      </div>

      {/* Charts */}
      <div className="row mb-4">
        <div className="col-md-7 mb-3">
          <div className="card shadow-sm p-3">
            <h5>Phân bố tồn kho theo nhóm</h5>
            <Bar data={barData} options={{
              plugins: { legend: { display: false } },
              responsive: true,
              scales: { x: { ticks: { maxRotation: 60, minRotation: 0 } } },
            }} />
          </div>
        </div>
        <div className="col-md-5 mb-3">
          <div className="card shadow-sm p-3">
            <h5>Tỷ lệ số lượng sản phẩm theo nhóm</h5>
            <Pie data={pieData} options={{ plugins: { legend: { position: 'bottom' } } }} />
          </div>
        </div>
      </div>

      {/* Top 10 products table */}
      <div className="card shadow-sm mb-4">
        <div className="card-header bg-light">
          <h5 className="mb-0"><i className="fa fa-sort-amount-desc me-2"></i>Top 10 sản phẩm tồn kho cao nhất</h5>
        </div>
        <div className="card-body p-0">
          <div className="table-responsive">
            <table className="table table-striped mb-0">
              <thead className="table-dark">
                <tr>
                  <th>Barcode</th>
                  <th>Tên sản phẩm</th>
                  <th>Nhóm SP</th>
                  <th className="text-end">Số lượng tồn</th>
                </tr>
              </thead>
              <tbody>
                {top10.map((item, idx) => (
                  <tr key={idx}>
                    <td>{item.Barcode}</td>
                    <td>{item['Tên sản phẩm']}</td>
                    <td>{item['Nhóm SP']}</td>
                    <td className="text-end">{item['Số lượng tồn']}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Conditional sections for negative, low and high stock */}
      {summary.negative_count > 0 && (
        <div className="card shadow-sm mb-4">
          <div className="card-header bg-danger text-white">
            <h5 className="mb-0"><i className="fa fa-exclamation-triangle me-2"></i>Sản phẩm tồn kho âm</h5>
          </div>
          <div className="card-body p-0">
            <div className="table-responsive">
              <table className="table table-striped mb-0">
                <thead className="table-danger">
                  <tr>
                    <th>Barcode</th>
                    <th>Tên sản phẩm</th>
                    <th>Nhóm SP</th>
                    <th className="text-end">Số lượng tồn</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.negative_products.map((item, idx) => (
                    <tr key={idx} className="table-danger">
                      <td>{item.Barcode}</td>
                      <td>{item['Tên sản phẩm']}</td>
                      <td>{item['Nhóm SP']}</td>
                      <td className="text-end">{item['Số lượng tồn']}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {summary.low_count > 0 && (
        <div className="card shadow-sm mb-4">
          <div className="card-header bg-warning">
            <h5 className="mb-0"><i className="fa fa-exclamation-circle me-2"></i>Sản phẩm tồn kho thấp (&lt; {summary.thresholds.low})</h5>
          </div>
          <div className="card-body p-0">
            <div className="table-responsive">
              <table className="table table-striped mb-0">
                <thead className="table-warning">
                  <tr>
                    <th>Barcode</th>
                    <th>Tên sản phẩm</th>
                    <th>Nhóm SP</th>
                    <th className="text-end">Số lượng tồn</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.low_products.map((item, idx) => (
                    <tr key={idx} className="table-warning">
                      <td>{item.Barcode}</td>
                      <td>{item['Tên sản phẩm']}</td>
                      <td>{item['Nhóm SP']}</td>
                      <td className="text-end">{item['Số lượng tồn']}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {summary.high_count > 0 && (
        <div className="card shadow-sm mb-4">
          <div className="card-header bg-warning">
            <h5 className="mb-0"><i className="fa fa-exclamation-circle me-2"></i>Sản phẩm tồn kho cao (&gt; {summary.thresholds.high})</h5>
          </div>
          <div className="card-body p-0">
            <div className="table-responsive">
              <table className="table table-striped mb-0">
                <thead className="table-warning">
                  <tr>
                    <th>Barcode</th>
                    <th>Tên sản phẩm</th>
                    <th>Nhóm SP</th>
                    <th className="text-end">Số lượng tồn</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.high_products.map((item, idx) => (
                    <tr key={idx} className="table-warning">
                      <td>{item.Barcode}</td>
                      <td>{item['Tên sản phẩm']}</td>
                      <td>{item['Nhóm SP']}</td>
                      <td className="text-end">{item['Số lượng tồn']}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}

export default App;