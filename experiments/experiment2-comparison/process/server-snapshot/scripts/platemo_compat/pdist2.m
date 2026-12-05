function dist = pdist2(x, y, metric, exponent)
    if nargin < 3
        metric = 'euclidean';
    end
    switch metric
        case 'cosine'
            cosine = (x*y') ./ (sqrt(sum(x.^2,2)) * sqrt(sum(y.^2,2))');
            cosine(cosine > 1) = 1;
            cosine(cosine < -1) = -1;
            dist = 1 - cosine;
        case {'euclidean','minkowski'}
            if strcmp(metric, 'euclidean')
                exponent = 2;
            end
            dist = zeros(rows(x), rows(y));
            for i = 1:rows(x)
                dist(i,:) = sum(abs(y - x(i,:)).^exponent, 2).^(1/exponent);
            end
        otherwise
            error('Unsupported pdist2 metric: %s', metric);
    end
end
